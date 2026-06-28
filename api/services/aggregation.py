"""Aggregation logic for viewer analytics, quiz analytics, and knowledge gaps.

These functions read raw sessions/events/attempts and compute the
materialized views the dashboard and SDK consume. They are pure-ish (take a
Session, return plain dicts/Pydantic models) so they can run both inside the
API and from the standalone worker.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import timezone
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.db_models import (
    PlaybackEvent,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    ScriptArtifact,
    Video,
    ViewerSession,
)
from shared.schemas.models import (
    AnalyticsResponse,
    ConceptGap,
    QuizAnalyticsResponse,
    RetentionPoint,
    RewatchSegment,
    SegmentAnalytics,
)

settings = get_settings()

# A segment is flagged for "fix this section" when this fraction of the
# viewers who reached it leave before finishing it. A steep within-segment
# drop localizes where the explanation broke down, which absolute retention
# (always lowest at the end) cannot.
DROP_OFF_ATTENTION_THRESHOLD = 0.25


def _studio_fix_url(job_id: str, concept_name: str, start_sec: float) -> str:
    prompt = (
        f"Regenerate the segment around {int(start_sec)}s of video {job_id} "
        f"covering the concept '{concept_name}'. Make it clearer and slower."
    )
    return f"{settings.simi_studio_url}?job_id={quote(job_id)}&prompt={quote(prompt)}"


def _studio_remediate_url(concept_name: str) -> str:
    prompt = (
        f"Create a focused 45-second deep dive explaining '{concept_name}' "
        f"for learners who found it confusing."
    )
    return f"{settings.simi_studio_url}?prompt={quote(prompt)}"


def compute_analytics(db: Session, video: Video) -> AnalyticsResponse:
    duration = max(1, int(round(video.duration_sec)))

    sessions = list(
        db.scalars(
            select(ViewerSession).where(ViewerSession.video_id == video.id)
        ).all()
    )
    total_views = len(sessions)
    unique_views = len({s.viewer_hash for s in sessions if s.viewer_hash})
    completed = sum(1 for s in sessions if s.completed)
    completion_rate = (completed / total_views) if total_views else 0.0

    # Retention curve: fraction of sessions whose furthest progress reached sec.
    retention_curve: list[RetentionPoint] = []
    for sec in range(0, duration + 1):
        reached = sum(1 for s in sessions if s.max_progress_sec >= sec)
        pct = (reached / total_views) if total_views else 0.0
        retention_curve.append(RetentionPoint(sec=sec, retained_pct=round(pct, 4)))

    # Rewatch heatmap: count rewatch/seek-back events per 1s bucket.
    rewatch_counts: dict[int, int] = defaultdict(int)
    rewatch_events = db.scalars(
        select(PlaybackEvent).where(
            PlaybackEvent.video_id == video.id,
            PlaybackEvent.event_type.in_(("rewatch", "seek")),
        )
    ).all()
    for ev in rewatch_events:
        # A backward seek marks the destination region as rewatched.
        if ev.event_type == "rewatch" or (
            ev.from_sec is not None
            and ev.to_sec is not None
            and ev.to_sec < ev.from_sec
        ):
            start = int(ev.to_sec if ev.to_sec is not None else ev.current_sec)
            rewatch_counts[start] += 1

    rewatch_segments = [
        RewatchSegment(start_sec=sec, end_sec=sec + 1, count=count)
        for sec, count in sorted(rewatch_counts.items())
        if count > 0
    ]

    # Per-segment analytics mapped to concepts via the script artifact.
    artifact = db.scalar(
        select(ScriptArtifact).where(ScriptArtifact.video_id == video.id)
    )
    retention_by_sec = {p.sec: p.retained_pct for p in retention_curve}
    segments_out: list[SegmentAnalytics] = []
    if artifact:
        for seg in artifact.segments:
            start = int(seg["start_sec"])
            end = int(seg["end_sec"])
            secs = list(range(start, max(start + 1, end)))
            vals = [retention_by_sec.get(s, 0.0) for s in secs]
            retention = sum(vals) / len(vals) if vals else 0.0

            # Within-segment drop: viewers present at the start who leave
            # before the end, as a fraction of those who reached the start.
            ret_start = retention_by_sec.get(start, 0.0)
            ret_end = retention_by_sec.get(min(end, duration), 0.0)
            drop_off_pct = (
                (ret_start - ret_end) / ret_start if ret_start > 0 else 0.0
            )

            rewatch_count = sum(
                rewatch_counts.get(s, 0) for s in range(start, end + 1)
            )
            needs = (
                drop_off_pct >= DROP_OFF_ATTENTION_THRESHOLD and total_views > 0
            )
            segments_out.append(
                SegmentAnalytics(
                    concept_id=seg["concept_id"],
                    concept_name=_concept_name(artifact, seg["concept_id"]),
                    start_sec=seg["start_sec"],
                    end_sec=seg["end_sec"],
                    retention=round(retention, 4),
                    drop_off_pct=round(max(0.0, drop_off_pct), 4),
                    rewatch_count=rewatch_count,
                    needs_attention=needs,
                    fix_url=_studio_fix_url(
                        video.job_id,
                        _concept_name(artifact, seg["concept_id"]),
                        seg["start_sec"],
                    )
                    if needs
                    else None,
                )
            )

    # Views over time bucketed by day.
    by_day: dict[str, int] = defaultdict(int)
    for s in sessions:
        day = s.started_at.replace(tzinfo=timezone.utc).date().isoformat()
        by_day[day] += 1
    views_over_time = [
        {"date": day, "views": count} for day, count in sorted(by_day.items())
    ]

    return AnalyticsResponse(
        video_id=video.id,
        job_id=video.job_id,
        title=video.title,
        duration_sec=video.duration_sec,
        total_views=total_views,
        unique_views=unique_views,
        completion_rate=round(completion_rate, 4),
        retention_curve=retention_curve,
        rewatch_segments=rewatch_segments,
        segments=segments_out,
        views_over_time=views_over_time,
    )


def _concept_name(artifact: ScriptArtifact, concept_id: str) -> str:
    for c in artifact.concepts:
        if c.get("id") == concept_id:
            return c.get("name", concept_id)
    return concept_id


def compute_quiz_analytics(db: Session, video: Video) -> QuizAnalyticsResponse:
    quiz = db.scalar(select(Quiz).where(Quiz.video_id == video.id))
    attempts = list(
        db.scalars(select(QuizAttempt).where(QuizAttempt.video_id == video.id)).all()
    )
    n = len(attempts)
    if not quiz or n == 0:
        return QuizAnalyticsResponse(
            video_id=video.id,
            quiz_id=quiz.id if quiz else None,
            attempts=0,
            pass_rate=0.0,
            average_score=0.0,
            question_miss_rates=[],
            concept_score_distribution=[],
        )

    pass_rate = sum(1 for a in attempts if a.passed) / n
    average_score = sum(a.score for a in attempts) / n

    questions = list(
        db.scalars(select(QuizQuestion).where(QuizQuestion.quiz_id == quiz.id)).all()
    )
    miss_rates = []
    for q in questions:
        answered = [a for a in attempts if q.id in a.answers]
        missed = sum(
            1 for a in answered if a.answers.get(q.id) != q.correct_index
        )
        miss_rate = (missed / len(answered)) if answered else 0.0
        miss_rates.append(
            {
                "question_id": q.id,
                "prompt": q.prompt,
                "concept_name": q.concept_name,
                "miss_rate": round(miss_rate, 4),
                "answered": len(answered),
            }
        )

    concept_scores: dict[str, list[float]] = defaultdict(list)
    for a in attempts:
        for cid, score in a.concept_scores.items():
            concept_scores[cid].append(score)
    distribution = [
        {
            "concept_id": cid,
            "concept_name": _concept_name(video.artifact, cid)
            if video.artifact
            else cid,
            "avg_score": round(sum(scores) / len(scores), 4),
            "samples": len(scores),
        }
        for cid, scores in concept_scores.items()
    ]

    return QuizAnalyticsResponse(
        video_id=video.id,
        quiz_id=quiz.id,
        attempts=n,
        pass_rate=round(pass_rate, 4),
        average_score=round(average_score, 4),
        question_miss_rates=miss_rates,
        concept_score_distribution=distribution,
    )


def _severity(avg_score: float) -> str:
    if avg_score >= 0.8:
        return "strong"
    if avg_score >= 0.6:
        return "shaky"
    return "needs_work"


def compute_knowledge_gaps(db: Session, org_id: str) -> list[ConceptGap]:
    """Aggregate quiz performance per concept across an org's videos."""
    videos = {
        v.id: v
        for v in db.scalars(select(Video).where(Video.org_id == org_id)).all()
    }
    if not videos:
        return []

    attempts = db.scalars(
        select(QuizAttempt).where(QuizAttempt.org_id == org_id)
    ).all()

    # concept_id -> {scores, learners, source_video_id, misses}
    agg: dict[str, dict] = {}
    for a in attempts:
        for cid, score in a.concept_scores.items():
            entry = agg.setdefault(
                cid,
                {
                    "scores": [],
                    "learners": set(),
                    "source_video_id": a.video_id,
                    "misses": 0,
                },
            )
            entry["scores"].append(score)
            entry["learners"].add(a.email or a.session_id)
            if score < 1.0:
                entry["misses"] += 1

    gaps: list[ConceptGap] = []
    for cid, entry in agg.items():
        scores = entry["scores"]
        avg = sum(scores) / len(scores) if scores else 0.0
        src_video = videos.get(entry["source_video_id"])
        concept_name = (
            _concept_name(src_video.artifact, cid)
            if src_video and src_video.artifact
            else cid
        )
        miss_count = entry["misses"]
        learner_count = len(entry["learners"])
        # Plan's ranking: prioritize concepts missed by many with low scores.
        priority = miss_count * (1 - avg)
        gaps.append(
            ConceptGap(
                concept_id=cid,
                concept_name=concept_name,
                source_video_id=entry["source_video_id"],
                source_job_id=src_video.job_id if src_video else "",
                source_video_title=src_video.title if src_video else "",
                avg_score=round(avg, 4),
                severity=_severity(avg),
                learner_count=learner_count,
                miss_count=miss_count,
                priority=round(priority, 4),
                remediate_url=_studio_remediate_url(concept_name),
            )
        )

    gaps.sort(key=lambda g: g.priority, reverse=True)
    return gaps
