"""SQLAlchemy ORM models for the Insights data layer.

The schema mirrors the entities in the implementation plan:
Video, ScriptArtifact, ShareLink, ViewerSession, PlaybackEvent, Quiz,
QuizQuestion, QuizAttempt. Concept gaps are computed on read from quiz
attempts rather than stored, which keeps the demo simple while matching
the materialized-aggregate shape the plan describes.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.database import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    org_id: Mapped[str] = mapped_column(String, index=True, default="demo-org")
    title: Mapped[str] = mapped_column(String, default="Untitled video")
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    video_url: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    artifact: Mapped["ScriptArtifact | None"] = relationship(
        back_populates="video", uselist=False, cascade="all, delete-orphan"
    )
    quiz: Mapped["Quiz | None"] = relationship(
        back_populates="video", uselist=False, cascade="all, delete-orphan"
    )
    share_links: Mapped[list["ShareLink"]] = relationship(
        back_populates="video", cascade="all, delete-orphan"
    )


class ScriptArtifact(Base):
    """Structured script + concept map persisted from the Simi pipeline."""

    __tablename__ = "script_artifacts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"), index=True)
    script: Mapped[str] = mapped_column(Text, default="")
    # concepts: [{id, name, summary, key_claim}]
    concepts: Mapped[list] = mapped_column(JSON, default=list)
    # segments: [{start_sec, end_sec, concept_id, text}]
    segments: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    video: Mapped[Video] = relationship(back_populates="artifact")


class ShareLink(Base):
    __tablename__ = "share_links"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    token: Mapped[str] = mapped_column(String, unique=True, index=True, default=_uuid)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"), index=True)
    org_id: Mapped[str] = mapped_column(String, index=True, default="demo-org")
    quiz_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    email_gate: Mapped[bool] = mapped_column(Boolean, default=False)
    tracking_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    video: Mapped[Video] = relationship(back_populates="share_links")


class ViewerSession(Base):
    __tablename__ = "viewer_sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    session_token: Mapped[str] = mapped_column(
        String, unique=True, index=True, default=_uuid
    )
    share_link_id: Mapped[str] = mapped_column(ForeignKey("share_links.id"), index=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"), index=True)
    org_id: Mapped[str] = mapped_column(String, index=True, default="demo-org")
    # Anonymous device hash; identifies unique viewers without PII.
    viewer_hash: Mapped[str] = mapped_column(String, index=True, default="")
    email: Mapped[str | None] = mapped_column(String, nullable=True)
    max_progress_sec: Mapped[float] = mapped_column(Float, default=0.0)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class PlaybackEvent(Base):
    __tablename__ = "playback_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("viewer_sessions.id"), index=True
    )
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"), index=True)
    # play | pause | progress | seek | rewatch | complete | drop_off
    event_type: Mapped[str] = mapped_column(String, index=True)
    current_sec: Mapped[float] = mapped_column(Float, default=0.0)
    from_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    to_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Quiz(Base):
    __tablename__ = "quizzes"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"), index=True)
    status: Mapped[str] = mapped_column(String, default="draft")  # draft | published
    pass_threshold: Mapped[float] = mapped_column(Float, default=0.7)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    video: Mapped[Video] = relationship(back_populates="quiz")
    questions: Mapped[list["QuizQuestion"]] = relationship(
        back_populates="quiz",
        cascade="all, delete-orphan",
        order_by="QuizQuestion.position",
    )


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    quiz_id: Mapped[str] = mapped_column(ForeignKey("quizzes.id"), index=True)
    concept_id: Mapped[str] = mapped_column(String, index=True)
    concept_name: Mapped[str] = mapped_column(String, default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    prompt: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON, default=list)
    correct_index: Mapped[int] = mapped_column(Integer, default=0)
    # True when the question tests the argument ("therefore"), not recall.
    tests_argument: Mapped[bool] = mapped_column(Boolean, default=False)

    quiz: Mapped[Quiz] = relationship(back_populates="questions")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    quiz_id: Mapped[str] = mapped_column(ForeignKey("quizzes.id"), index=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("viewer_sessions.id"), index=True
    )
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"), index=True)
    org_id: Mapped[str] = mapped_column(String, index=True, default="demo-org")
    email: Mapped[str | None] = mapped_column(String, nullable=True)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    # answers: {question_id: selected_index}
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    # concept_scores: {concept_id: 0.0..1.0}
    concept_scores: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
