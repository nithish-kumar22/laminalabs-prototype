"""Org-level knowledge gap dashboard endpoints (Phase 3)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.database import get_db
from api.deps import require_api_key
from api.db_models import Video
from api.services.aggregation import compute_knowledge_gaps
from shared.schemas.models import ConceptGap, KnowledgeGapResponse

settings = get_settings()
router = APIRouter(prefix="/v1/orgs", tags=["orgs"])


@router.get("/{org_id}/knowledge-gaps", response_model=KnowledgeGapResponse)
def knowledge_gaps(
    org_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> KnowledgeGapResponse:
    gaps = compute_knowledge_gaps(db, org_id)
    return KnowledgeGapResponse(org_id=org_id, gaps=gaps)


@router.get("/{org_id}/knowledge-gaps/{concept_id}", response_model=ConceptGap)
def knowledge_gap_detail(
    org_id: str,
    concept_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> ConceptGap:
    gaps = compute_knowledge_gaps(db, org_id)
    for gap in gaps:
        if gap.concept_id == concept_id:
            return gap
    raise HTTPException(status_code=404, detail="Concept gap not found")


@router.post("/{org_id}/knowledge-gaps/{concept_id}/remediate")
def remediate_gap(
    org_id: str,
    concept_id: str,
    prompt: str | None = None,
    db: Session = Depends(get_db),
    _: str = Depends(require_api_key),
) -> dict:
    """Return a Simi studio deep link to generate a targeted remediation video.

    In production this could call the lamina-sdk `submit` directly. For the
    demo we return the prepared prompt + studio URL so the loop is explicit.
    """
    gaps = compute_knowledge_gaps(db, org_id)
    gap = next((g for g in gaps if g.concept_id == concept_id), None)
    if gap is None:
        raise HTTPException(status_code=404, detail="Concept gap not found")

    final_prompt = prompt or (
        f"Create a focused 45-second deep dive explaining "
        f"'{gap.concept_name}' for learners who found it confusing."
    )
    return {
        "concept_id": concept_id,
        "concept_name": gap.concept_name,
        "prompt": final_prompt,
        "studio_url": gap.remediate_url,
        "source_video_id": gap.source_video_id,
    }
