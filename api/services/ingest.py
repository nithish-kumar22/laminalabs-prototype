"""Persist a script artifact from the Simi pipeline and trigger quiz generation.

This is the heart of the Phase 0 integration hook: when a Simi job completes,
the generation service posts its structured script + concept map here. We
upsert the Video, store the artifact, and auto-generate a draft quiz so the
creator has something to review immediately.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db_models import Quiz, QuizQuestion, ScriptArtifact, Video
from api.services.quizgen import generate_questions
from shared.schemas.models import VideoArtifactIn


def upsert_video_from_artifact(db: Session, payload: VideoArtifactIn) -> Video:
    video = db.scalar(select(Video).where(Video.job_id == payload.job_id))
    if video is None:
        video = Video(job_id=payload.job_id)
        db.add(video)

    video.org_id = payload.org_id
    video.title = payload.title
    video.duration_sec = payload.duration_sec
    video.video_url = payload.video_url
    db.flush()

    concepts = [c.model_dump() for c in payload.concepts]
    segments = [s.model_dump() for s in payload.segments]

    artifact = db.scalar(
        select(ScriptArtifact).where(ScriptArtifact.video_id == video.id)
    )
    if artifact is None:
        artifact = ScriptArtifact(video_id=video.id)
        db.add(artifact)
    artifact.script = payload.script
    artifact.concepts = concepts
    artifact.segments = segments
    db.flush()

    if payload.generate_quiz and concepts:
        _regenerate_quiz(db, video, concepts)

    db.commit()
    db.refresh(video)
    return video


def _regenerate_quiz(db: Session, video: Video, concepts: list[dict]) -> Quiz:
    """Create or replace the draft quiz for a video from its concept map."""
    existing = db.scalar(select(Quiz).where(Quiz.video_id == video.id))
    if existing is not None:
        db.delete(existing)
        db.flush()

    quiz = Quiz(video_id=video.id, status="draft")
    db.add(quiz)
    db.flush()

    for q in generate_questions(concepts):
        db.add(
            QuizQuestion(
                quiz_id=quiz.id,
                concept_id=q["concept_id"],
                concept_name=q["concept_name"],
                position=q["position"],
                prompt=q["prompt"],
                options=q["options"],
                correct_index=q["correct_index"],
                tests_argument=q["tests_argument"],
            )
        )
    db.flush()
    return quiz


def regenerate_quiz(db: Session, video: Video) -> Quiz:
    artifact = db.scalar(
        select(ScriptArtifact).where(ScriptArtifact.video_id == video.id)
    )
    concepts = artifact.concepts if artifact else []
    quiz = _regenerate_quiz(db, video, concepts)
    db.commit()
    db.refresh(quiz)
    return quiz
