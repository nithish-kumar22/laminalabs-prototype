"""Quiz endpoints (Phase 2): creator editing, public serving, and scoring."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.database import get_db
from api.deps import require_api_key
from api.db_models import (
    Quiz,
    QuizAttempt,
    QuizQuestion,
    ShareLink,
    Video,
    ViewerSession,
)
from api.services.aggregation import compute_quiz_analytics
from api.services.ingest import regenerate_quiz
from shared.schemas.models import (
    QuizAnalyticsResponse,
    QuizAttemptIn,
    QuizAttemptResult,
    QuizOut,
    QuizPublicOut,
    QuizQuestionOut,
    QuizQuestionPublic,
    QuizQuestionUpdate,
)

router = APIRouter(prefix="/v1", tags=["quiz"])


def _get_video(db: Session, job_id: str) -> Video:
    video = db.scalar(select(Video).where(Video.job_id == job_id))
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return video


def _quiz_out(quiz: Quiz) -> QuizOut:
    return QuizOut(
        id=quiz.id,
        video_id=quiz.video_id,
        status=quiz.status,
        pass_threshold=quiz.pass_threshold,
        questions=[
            QuizQuestionOut(
                id=q.id,
                concept_id=q.concept_id,
                concept_name=q.concept_name,
                position=q.position,
                prompt=q.prompt,
                options=q.options,
                correct_index=q.correct_index,
                tests_argument=q.tests_argument,
            )
            for q in quiz.questions
        ],
    )


@router.get("/videos/{job_id}/quiz", response_model=QuizOut)
def get_quiz(
    job_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> QuizOut:
    video = _get_video(db, job_id)
    if video.quiz is None:
        raise HTTPException(status_code=404, detail="No quiz for this video")
    return _quiz_out(video.quiz)


@router.post("/videos/{job_id}/quiz/generate", response_model=QuizOut)
def generate_quiz(
    job_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> QuizOut:
    video = _get_video(db, job_id)
    quiz = regenerate_quiz(db, video)
    return _quiz_out(quiz)


@router.patch(
    "/videos/{job_id}/quiz/questions/{question_id}", response_model=QuizQuestionOut
)
def update_question(
    job_id: str,
    question_id: str,
    update: QuizQuestionUpdate,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> QuizQuestionOut:
    video = _get_video(db, job_id)
    question = db.scalar(
        select(QuizQuestion).where(QuizQuestion.id == question_id)
    )
    if question is None or video.quiz is None or question.quiz_id != video.quiz.id:
        raise HTTPException(status_code=404, detail="Question not found")

    if update.prompt is not None:
        question.prompt = update.prompt
    if update.options is not None:
        question.options = update.options
    if update.correct_index is not None:
        question.correct_index = update.correct_index
    db.commit()
    db.refresh(question)
    return QuizQuestionOut(
        id=question.id,
        concept_id=question.concept_id,
        concept_name=question.concept_name,
        position=question.position,
        prompt=question.prompt,
        options=question.options,
        correct_index=question.correct_index,
        tests_argument=question.tests_argument,
    )


@router.post("/videos/{job_id}/quiz/publish", response_model=QuizOut)
def publish_quiz(
    job_id: str,
    pass_threshold: float | None = None,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> QuizOut:
    video = _get_video(db, job_id)
    if video.quiz is None:
        raise HTTPException(status_code=404, detail="No quiz for this video")
    video.quiz.status = "published"
    if pass_threshold is not None:
        video.quiz.pass_threshold = pass_threshold
    db.commit()
    db.refresh(video.quiz)
    return _quiz_out(video.quiz)


@router.get("/videos/{job_id}/quiz/analytics", response_model=QuizAnalyticsResponse)
def quiz_analytics(
    job_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> QuizAnalyticsResponse:
    video = _get_video(db, job_id)
    return compute_quiz_analytics(db, video)


# --- Public (viewer) quiz endpoints -----------------------------------------


@router.get("/share/{token}/quiz", response_model=QuizPublicOut)
def public_quiz(token: str, db: Session = Depends(get_db)) -> QuizPublicOut:
    link = db.scalar(select(ShareLink).where(ShareLink.token == token))
    if link is None or not link.quiz_enabled:
        raise HTTPException(status_code=404, detail="No quiz available")
    quiz = db.scalar(
        select(Quiz).where(Quiz.video_id == link.video_id, Quiz.status == "published")
    )
    if quiz is None:
        raise HTTPException(status_code=404, detail="No published quiz")
    return QuizPublicOut(
        id=quiz.id,
        pass_threshold=quiz.pass_threshold,
        questions=[
            QuizQuestionPublic(
                id=q.id,
                concept_id=q.concept_id,
                prompt=q.prompt,
                options=q.options,
            )
            for q in quiz.questions
        ],
    )


@router.post(
    "/insights/sessions/{session_token}/quiz", response_model=QuizAttemptResult
)
def submit_attempt(
    session_token: str,
    payload: QuizAttemptIn,
    db: Session = Depends(get_db),
) -> QuizAttemptResult:
    session = db.scalar(
        select(ViewerSession).where(ViewerSession.session_token == session_token)
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    quiz = db.scalar(
        select(Quiz).where(
            Quiz.video_id == session.video_id, Quiz.status == "published"
        )
    )
    if quiz is None:
        raise HTTPException(status_code=404, detail="No published quiz")

    questions = list(quiz.questions)
    correct_map = {q.id: q.correct_index for q in questions}
    concept_of = {q.id: q.concept_id for q in questions}

    concept_scores: dict[str, float] = {}
    correct_count = 0
    for q in questions:
        chosen = payload.answers.get(q.id)
        is_correct = chosen is not None and chosen == q.correct_index
        if is_correct:
            correct_count += 1
        concept_scores[concept_of[q.id]] = 1.0 if is_correct else 0.0

    score = correct_count / len(questions) if questions else 0.0
    passed = score >= quiz.pass_threshold

    attempt = QuizAttempt(
        quiz_id=quiz.id,
        session_id=session.id,
        video_id=session.video_id,
        org_id=session.org_id,
        email=session.email,
        score=score,
        passed=passed,
        answers=payload.answers,
        concept_scores=concept_scores,
    )
    db.add(attempt)
    db.commit()

    return QuizAttemptResult(
        score=round(score, 4),
        passed=passed,
        concept_scores=concept_scores,
        correct=correct_map,
    )
