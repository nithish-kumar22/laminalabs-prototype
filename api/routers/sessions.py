"""Viewer-side session + playback event ingestion (Phase 1).

These endpoints are unauthenticated (viewers are anonymous) but every write is
scoped to a session token issued at session start, and only against a valid
share link. This is what the embed/share player beacons into.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.database import get_db
from api.db_models import PlaybackEvent, ShareLink, ViewerSession
from shared.schemas.models import EventIn, SessionCreate, SessionOut

router = APIRouter(prefix="/v1/insights", tags=["viewer"])


@router.post("/sessions", response_model=SessionOut)
def start_session(
    payload: SessionCreate,
    db: Session = Depends(get_db),
) -> SessionOut:
    link = db.scalar(
        select(ShareLink).where(ShareLink.token == payload.share_token)
    )
    if link is None:
        raise HTTPException(status_code=404, detail="Share link not found")

    if link.email_gate and not payload.email:
        raise HTTPException(status_code=400, detail="Email required for this video")

    session = ViewerSession(
        share_link_id=link.id,
        video_id=link.video_id,
        org_id=link.org_id,
        viewer_hash=payload.viewer_hash or "",
        email=payload.email,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    return SessionOut(
        session_token=session.session_token,
        video_id=session.video_id,
        quiz_enabled=link.quiz_enabled,
        tracking_enabled=link.tracking_enabled,
    )


def _get_session(db: Session, session_token: str) -> ViewerSession:
    session = db.scalar(
        select(ViewerSession).where(ViewerSession.session_token == session_token)
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.post("/sessions/{session_token}/events", status_code=204)
def record_event(
    session_token: str,
    event: EventIn,
    db: Session = Depends(get_db),
) -> None:
    session = _get_session(db, session_token)

    # Respect creator opt-out: skip persistence if tracking disabled.
    link = db.scalar(
        select(ShareLink).where(ShareLink.id == session.share_link_id)
    )
    if link is not None and not link.tracking_enabled:
        return None

    db.add(
        PlaybackEvent(
            session_id=session.id,
            video_id=session.video_id,
            event_type=event.event_type,
            current_sec=event.current_sec,
            from_sec=event.from_sec,
            to_sec=event.to_sec,
        )
    )

    session.last_seen_at = datetime.now(timezone.utc)
    if event.event_type in ("progress", "play", "pause", "drop_off"):
        session.max_progress_sec = max(session.max_progress_sec, event.current_sec)
    if event.event_type == "complete":
        session.completed = True
        session.max_progress_sec = max(session.max_progress_sec, event.current_sec)

    db.commit()
    return None
