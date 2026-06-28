"""Creator-facing video, share link, and analytics endpoints (API key auth)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.database import get_db
from api.deps import require_api_key
from api.db_models import ShareLink, Video
from api.services.aggregation import compute_analytics
from shared.schemas.models import AnalyticsResponse, ShareLinkOut, VideoOut

settings = get_settings()
router = APIRouter(prefix="/v1", tags=["videos"])


def _video_out(video: Video) -> VideoOut:
    return VideoOut(
        id=video.id,
        job_id=video.job_id,
        org_id=video.org_id,
        title=video.title,
        duration_sec=video.duration_sec,
        video_url=video.video_url,
        created_at=video.created_at,
        concepts=video.artifact.concepts if video.artifact else [],
        has_quiz=video.quiz is not None,
        share_token=video.share_links[0].token if video.share_links else None,
    )


def _get_video_by_job(db: Session, job_id: str) -> Video:
    video = db.scalar(select(Video).where(Video.job_id == job_id))
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return video


def _share_out(link: ShareLink) -> ShareLinkOut:
    base = settings.public_base_url
    return ShareLinkOut(
        token=link.token,
        video_id=link.video_id,
        quiz_enabled=link.quiz_enabled,
        email_gate=link.email_gate,
        tracking_enabled=link.tracking_enabled,
        share_url=f"{base}/viewer/?t={link.token}",
        embed_url=f"{base}/viewer/?t={link.token}&embed=1",
    )


@router.get("/videos", response_model=list[VideoOut])
def list_videos(
    org_id: str | None = None,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> list[VideoOut]:
    stmt = select(Video).order_by(Video.created_at.desc())
    if org_id:
        stmt = stmt.where(Video.org_id == org_id)
    return [_video_out(v) for v in db.scalars(stmt).all()]


@router.get("/videos/{job_id}", response_model=VideoOut)
def get_video(
    job_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> VideoOut:
    return _video_out(_get_video_by_job(db, job_id))


@router.post("/videos/{job_id}/share-links", response_model=ShareLinkOut)
def create_share_link(
    job_id: str,
    quiz_enabled: bool = True,
    email_gate: bool = False,
    tracking_enabled: bool = True,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> ShareLinkOut:
    video = _get_video_by_job(db, job_id)
    link = ShareLink(
        video_id=video.id,
        org_id=video.org_id,
        quiz_enabled=quiz_enabled,
        email_gate=email_gate,
        tracking_enabled=tracking_enabled,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return _share_out(link)


@router.get("/videos/{job_id}/share-links", response_model=list[ShareLinkOut])
def list_share_links(
    job_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> list[ShareLinkOut]:
    video = _get_video_by_job(db, job_id)
    return [_share_out(link) for link in video.share_links]


@router.get("/videos/{job_id}/analytics", response_model=AnalyticsResponse)
def video_analytics(
    job_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> AnalyticsResponse:
    video = _get_video_by_job(db, job_id)
    return compute_analytics(db, video)
