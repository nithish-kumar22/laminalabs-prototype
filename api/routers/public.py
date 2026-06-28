"""Public, unauthenticated metadata for the viewer/embed player."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.database import get_db
from api.db_models import ShareLink

router = APIRouter(prefix="/v1/share", tags=["public"])


@router.get("/{token}")
def share_metadata(token: str, db: Session = Depends(get_db)) -> dict:
    link = db.scalar(select(ShareLink).where(ShareLink.token == token))
    if link is None:
        raise HTTPException(status_code=404, detail="Share link not found")
    video = link.video
    return {
        "share_token": link.token,
        "video_id": video.id,
        "title": video.title,
        "duration_sec": video.duration_sec,
        "video_url": video.video_url,
        "quiz_enabled": link.quiz_enabled,
        "email_gate": link.email_gate,
        "tracking_enabled": link.tracking_enabled,
    }
