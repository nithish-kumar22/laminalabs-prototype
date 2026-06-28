"""Seed realistic demo data so all three dashboards have something to show.

Builds the B2B scenarios from the proposal (pet daycare onboarding, SaaS
support training, a recursion lesson), then simulates viewer behavior with a
deliberate drop-off cliff on one concept per video and quiz attempts that
leave a clear knowledge gap. This is what makes "fix this section" and the
Knowledge Gap Dashboard light up without any manual clicking.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from api.db_models import (
    PlaybackEvent,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    ScriptArtifact,
    ShareLink,
    Video,
    ViewerSession,
)
from api.services.ingest import upsert_video_from_artifact
from shared.schemas.models import Concept, Segment, VideoArtifactIn

ORG_ID = "demo-org"

# Each scenario: video metadata + concept map + which concept is the weak one
# (where viewers drop off and fail the quiz).
SCENARIOS = [
    {
        "job_id": "job_vacc_001",
        "title": "Dog Vaccination Schedule for New Clients",
        "duration": 60,
        "video_url": "https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/360/Big_Buck_Bunny_360_10s_1MB.mp4",
        "concepts": [
            ("c_intro", "Why vaccines matter", "Vaccines prevent common, dangerous canine diseases.", "Skipping vaccines puts the whole daycare population at risk."),
            ("c_core", "Core vs non-core vaccines", "Core vaccines are required for all dogs; non-core depend on lifestyle.", "Every dog needs core vaccines regardless of breed or age."),
            ("c_timing", "The puppy vaccination timeline", "Puppies get a series of shots every 3-4 weeks until 16 weeks.", "Timing matters because maternal antibodies block early shots."),
            ("c_booster", "Why boosters are needed", "Immunity fades, so boosters re-trigger the immune response.", "A single shot is not lifelong; boosters maintain protection."),
            ("c_call", "When to call the vet", "Watch for lethargy or swelling after a shot.", "Mild reactions are normal; severe ones need a vet immediately."),
        ],
        "weak": "c_booster",
    },
    {
        "job_id": "job_support_002",
        "title": "Day-One Support Agent Training: Escalation Triggers",
        "duration": 75,
        "video_url": "https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/360/Big_Buck_Bunny_360_10s_1MB.mp4",
        "concepts": [
            ("c_tone", "Setting the right tone", "Lead with empathy and acknowledge the issue.", "Customers calm down when they feel heard first."),
            ("c_triage", "Triaging a ticket", "Classify by severity and product area before acting.", "Correct triage routes the ticket to the right team fast."),
            ("c_escalate", "Escalation triggers", "Escalate on data loss, security, or repeated failures.", "Some issues must skip the queue and go straight to on-call."),
            ("c_refund", "Refund authority limits", "Agents can refund up to one billing cycle without approval.", "Beyond the limit, a manager sign-off is required."),
            ("c_log", "Logging the resolution", "Record root cause and steps taken for every ticket.", "Good logs turn one fix into reusable team knowledge."),
        ],
        "weak": "c_escalate",
    },
    {
        "job_id": "job_recursion_003",
        "title": "Understanding Recursion",
        "duration": 50,
        "video_url": "https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/360/Big_Buck_Bunny_360_10s_1MB.mp4",
        "concepts": [
            ("c_def", "What recursion is", "A function that calls itself on a smaller input.", "Recursion solves a problem in terms of itself."),
            ("c_base", "The base case", "The condition that stops the recursion.", "Without a base case, recursion never terminates."),
            ("c_stack", "The call stack", "Each call adds a frame until the base case returns.", "The stack unwinds in reverse once the base case is hit."),
            ("c_trace", "Tracing a recursive call", "Follow each call and return value step by step.", "Tracing reveals how sub-results combine into the answer."),
        ],
        "weak": "c_stack",
    },
]


def _make_segments(concepts: list[tuple], duration: int) -> list[Segment]:
    n = len(concepts)
    span = duration / n
    segs = []
    for i, (cid, *_rest) in enumerate(concepts):
        segs.append(
            Segment(
                start_sec=round(i * span, 1),
                end_sec=round((i + 1) * span, 1),
                concept_id=cid,
                text=concepts[i][1],
            )
        )
    return segs


def _weak_segment_window(scenario: dict) -> tuple[float, float]:
    concepts = scenario["concepts"]
    duration = scenario["duration"]
    span = duration / len(concepts)
    idx = next(i for i, c in enumerate(concepts) if c[0] == scenario["weak"])
    return idx * span, (idx + 1) * span


def _clear(db) -> None:
    for model in (
        QuizAttempt,
        PlaybackEvent,
        QuizQuestion,
        Quiz,
        ViewerSession,
        ShareLink,
        ScriptArtifact,
        Video,
    ):
        db.execute(delete(model))
    db.commit()


def seed(db, reset: bool = True, seed_value: int = 7) -> dict:
    if reset:
        _clear(db)

    rng = random.Random(seed_value)
    summary = {"videos": 0, "sessions": 0, "attempts": 0}
    now = datetime.now(timezone.utc)

    for scenario in SCENARIOS:
        concepts = [
            Concept(id=c[0], name=c[1], summary=c[2], key_claim=c[3])
            for c in scenario["concepts"]
        ]
        segments = _make_segments(scenario["concepts"], scenario["duration"])
        payload = VideoArtifactIn(
            job_id=scenario["job_id"],
            org_id=ORG_ID,
            title=scenario["title"],
            duration_sec=float(scenario["duration"]),
            video_url=scenario["video_url"],
            script="\n".join(c.summary for c in concepts),
            concepts=concepts,
            segments=segments,
            generate_quiz=True,
        )
        video = upsert_video_from_artifact(db, payload)

        # Publish the quiz so viewers can take it.
        quiz = db.scalar(select(Quiz).where(Quiz.video_id == video.id))
        quiz.status = "published"
        db.commit()

        # Create a public share link with quiz + tracking enabled.
        link = ShareLink(
            video_id=video.id,
            org_id=ORG_ID,
            quiz_enabled=True,
            email_gate=False,
            tracking_enabled=True,
        )
        db.add(link)
        db.commit()
        db.refresh(link)

        _simulate_views(db, video, link, scenario, rng, now)
        summary["videos"] += 1

    summary["sessions"] = db.scalar(select(_count(ViewerSession)))
    summary["attempts"] = db.scalar(select(_count(QuizAttempt)))
    return summary


def _count(model):
    from sqlalchemy import func

    return func.count(model.id)


def _simulate_views(db, video, link, scenario, rng: random.Random, now) -> None:
    duration = scenario["duration"]
    weak_start, weak_end = _weak_segment_window(scenario)
    drop_center = (weak_start + weak_end) / 2
    n_views = rng.randint(34, 52)

    quiz = db.scalar(select(Quiz).where(Quiz.video_id == video.id))
    questions = list(quiz.questions)
    weak_concept = scenario["weak"]

    for _ in range(n_views):
        started = now - timedelta(days=rng.randint(0, 13), minutes=rng.randint(0, 1400))
        # ~55% of viewers hit the drop-off cliff around the weak concept.
        if rng.random() < 0.55:
            max_progress = rng.uniform(drop_center - 4, drop_center + 4)
            completed = False
        else:
            max_progress = rng.uniform(duration * 0.92, duration)
            completed = True
        max_progress = max(0.0, min(float(duration), max_progress))

        session = ViewerSession(
            share_link_id=link.id,
            video_id=video.id,
            org_id=ORG_ID,
            viewer_hash=f"viewer_{rng.randint(1, 60)}",
            email=None,
            max_progress_sec=max_progress,
            completed=completed,
            started_at=started,
            last_seen_at=started,
        )
        db.add(session)
        db.flush()

        # Progress heartbeats every 5s up to where they stopped.
        t = 0.0
        while t <= max_progress:
            db.add(
                PlaybackEvent(
                    session_id=session.id,
                    video_id=video.id,
                    event_type="progress",
                    current_sec=round(t, 1),
                    created_at=started,
                )
            )
            t += 5
        if completed:
            db.add(
                PlaybackEvent(
                    session_id=session.id,
                    video_id=video.id,
                    event_type="complete",
                    current_sec=float(duration),
                    created_at=started,
                )
            )
        else:
            db.add(
                PlaybackEvent(
                    session_id=session.id,
                    video_id=video.id,
                    event_type="drop_off",
                    current_sec=round(max_progress, 1),
                    created_at=started,
                )
            )

        # Rewatch behavior clusters on the confusing weak segment.
        if rng.random() < 0.5:
            db.add(
                PlaybackEvent(
                    session_id=session.id,
                    video_id=video.id,
                    event_type="rewatch",
                    from_sec=round(weak_end, 1),
                    to_sec=round(weak_start, 1),
                    created_at=started,
                )
            )

        # Quiz attempt for viewers who finished (and a few who dropped off).
        if completed or rng.random() < 0.2:
            _simulate_attempt(
                db, video, quiz, questions, session, weak_concept, rng, started
            )

    db.commit()


def _simulate_attempt(
    db, video, quiz, questions, session, weak_concept, rng, started
) -> None:
    answers: dict[str, int] = {}
    concept_scores: dict[str, float] = {}
    correct_count = 0
    for q in questions:
        # Most concepts: 85% correct. Weak concept: 35% correct.
        p_correct = 0.35 if q.concept_id == weak_concept else 0.85
        if rng.random() < p_correct:
            chosen = q.correct_index
            correct_count += 1
            concept_scores[q.concept_id] = 1.0
        else:
            wrong = [i for i in range(len(q.options)) if i != q.correct_index]
            chosen = rng.choice(wrong) if wrong else q.correct_index
            concept_scores[q.concept_id] = 0.0
        answers[q.id] = chosen

    score = correct_count / len(questions) if questions else 0.0
    db.add(
        QuizAttempt(
            quiz_id=quiz.id,
            session_id=session.id,
            video_id=video.id,
            org_id=ORG_ID,
            email=session.email,
            score=score,
            passed=score >= quiz.pass_threshold,
            answers=answers,
            concept_scores=concept_scores,
            created_at=started,
        )
    )
