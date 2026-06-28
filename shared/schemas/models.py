"""Pydantic request/response models shared by the API and the SDK.

These define the public contract for Simi Insights. The same module is
imported by the SDK extension so client and server never drift.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


# --- Script artifact (Phase 0 ingest) ---------------------------------------


class Concept(BaseModel):
    id: str
    name: str
    summary: str = ""
    # The "therefore" of the concept: the conclusion the video argues for.
    key_claim: str = ""


class Segment(BaseModel):
    start_sec: float
    end_sec: float
    concept_id: str
    text: str = ""


class VideoArtifactIn(BaseModel):
    """Payload the Simi pipeline posts when a job completes."""

    job_id: str
    org_id: str = "demo-org"
    title: str = "Untitled video"
    duration_sec: float
    video_url: str | None = None
    script: str = ""
    concepts: list[Concept] = Field(default_factory=list)
    segments: list[Segment] = Field(default_factory=list)
    generate_quiz: bool = True


class VideoOut(BaseModel):
    id: str
    job_id: str
    org_id: str
    title: str
    duration_sec: float
    video_url: str | None = None
    created_at: datetime
    concepts: list[Concept] = Field(default_factory=list)
    has_quiz: bool = False
    share_token: str | None = None


# --- Share links -------------------------------------------------------------


class ShareLinkOut(BaseModel):
    token: str
    video_id: str
    quiz_enabled: bool
    email_gate: bool
    tracking_enabled: bool
    share_url: str
    embed_url: str


# --- Viewer sessions + playback events (Phase 1) ----------------------------


class SessionCreate(BaseModel):
    share_token: str
    viewer_hash: str = ""
    email: str | None = None


class SessionOut(BaseModel):
    session_token: str
    video_id: str
    quiz_enabled: bool
    tracking_enabled: bool


class EventIn(BaseModel):
    event_type: str  # play | pause | progress | seek | rewatch | complete | drop_off
    current_sec: float = 0.0
    from_sec: float | None = None
    to_sec: float | None = None


# --- Analytics responses (Phase 1) ------------------------------------------


class RetentionPoint(BaseModel):
    sec: int
    retained_pct: float


class RewatchSegment(BaseModel):
    start_sec: int
    end_sec: int
    count: int


class SegmentAnalytics(BaseModel):
    concept_id: str
    concept_name: str
    start_sec: float
    end_sec: float
    # Average retention across the segment, 0..1.
    retention: float
    # Fraction of remaining viewers who leave during this segment, 0..1.
    drop_off_pct: float
    rewatch_count: int
    needs_attention: bool
    fix_url: str | None = None


class AnalyticsResponse(BaseModel):
    video_id: str
    job_id: str
    title: str
    duration_sec: float
    total_views: int
    unique_views: int
    completion_rate: float
    retention_curve: list[RetentionPoint]
    rewatch_segments: list[RewatchSegment]
    segments: list[SegmentAnalytics]
    views_over_time: list[dict] = Field(default_factory=list)


# --- Quizzes (Phase 2) -------------------------------------------------------


class QuizQuestionOut(BaseModel):
    id: str
    concept_id: str
    concept_name: str
    position: int
    prompt: str
    options: list[str]
    correct_index: int
    tests_argument: bool


class QuizOut(BaseModel):
    id: str
    video_id: str
    status: str
    pass_threshold: float
    questions: list[QuizQuestionOut]


class QuizQuestionPublic(BaseModel):
    """Viewer-facing question with the answer key stripped out."""

    id: str
    concept_id: str
    prompt: str
    options: list[str]


class QuizPublicOut(BaseModel):
    id: str
    pass_threshold: float
    questions: list[QuizQuestionPublic]


class QuizQuestionUpdate(BaseModel):
    prompt: str | None = None
    options: list[str] | None = None
    correct_index: int | None = None


class QuizAttemptIn(BaseModel):
    answers: dict[str, int]  # question_id -> selected option index


class QuizAttemptResult(BaseModel):
    score: float
    passed: bool
    concept_scores: dict[str, float]
    correct: dict[str, int]  # question_id -> correct index (revealed after submit)


class QuizAnalyticsResponse(BaseModel):
    video_id: str
    quiz_id: str | None
    attempts: int
    pass_rate: float
    average_score: float
    question_miss_rates: list[dict]
    concept_score_distribution: list[dict]


# --- Knowledge gaps (Phase 3) -----------------------------------------------


class ConceptGap(BaseModel):
    concept_id: str
    concept_name: str
    source_video_id: str
    source_job_id: str
    source_video_title: str
    avg_score: float
    severity: str  # strong | shaky | needs_work
    learner_count: int
    miss_count: int
    priority: float
    remediate_url: str


class KnowledgeGapResponse(BaseModel):
    org_id: str
    gaps: list[ConceptGap]
