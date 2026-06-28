"""Internal endpoints used by the Simi generation pipeline.

Not part of the public SDK. Authenticated with a shared secret header.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.database import get_db
from api.deps import require_internal_secret
from api.services.ingest import upsert_video_from_artifact
from shared.schemas.models import VideoArtifactIn, VideoOut

router = APIRouter(prefix="/internal", tags=["internal"])


@router.post("/videos/{job_id}/artifact", response_model=VideoOut)
def ingest_artifact(
    job_id: str,
    payload: VideoArtifactIn,
    db: Session = Depends(get_db),
    _: str = Depends(require_internal_secret),
) -> VideoOut:
    """Persist the structured script + concept map for a completed Simi job.

    Called on `job.completed` / `output.ready`. Creates the Video record and
    auto-generates a draft quiz from the concept map.
    """
    payload.job_id = job_id
    video = upsert_video_from_artifact(db, payload)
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
