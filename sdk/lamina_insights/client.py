"""Async client for the Simi Insights API.

Intentionally dependency-light (httpx only) and returns plain dicts so it can
ship independently of the server package, the same way `lamina-sdk` does.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_BASE_URL = "https://api.laminalabs.ai"


class InsightsClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        key = api_key or os.environ.get("LAMINA_API_KEY")
        if not key:
            raise ValueError(
                "api_key is required (or set LAMINA_API_KEY)."
            )
        self._base_url = (base_url or os.environ.get("LAMINA_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers={"x-api-key": key},
            timeout=timeout,
        )

    async def __aenter__(self) -> "InsightsClient":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, **params: Any) -> Any:
        res = await self._client.get(path, params={k: v for k, v in params.items() if v is not None})
        res.raise_for_status()
        return res.json()

    async def _post(self, path: str, **params: Any) -> Any:
        res = await self._client.post(path, params={k: v for k, v in params.items() if v is not None})
        res.raise_for_status()
        return res.json()

    # --- Videos ---------------------------------------------------------------

    async def list_videos(self, org_id: str | None = None) -> list[dict]:
        return await self._get("/v1/videos", org_id=org_id)

    async def create_share_link(
        self,
        job_id: str,
        *,
        quiz_enabled: bool = True,
        email_gate: bool = False,
        tracking_enabled: bool = True,
    ) -> dict:
        return await self._post(
            f"/v1/videos/{job_id}/share-links",
            quiz_enabled=quiz_enabled,
            email_gate=email_gate,
            tracking_enabled=tracking_enabled,
        )

    # --- Component 1: Analytics ----------------------------------------------

    async def get_analytics(self, job_id: str) -> dict:
        """Completion rate, retention curve, drop-off + rewatch, per concept."""
        return await self._get(f"/v1/videos/{job_id}/analytics")

    # --- Component 2: Knowledge checks ---------------------------------------

    async def get_quiz(self, job_id: str) -> dict:
        return await self._get(f"/v1/videos/{job_id}/quiz")

    async def generate_quiz(self, job_id: str) -> dict:
        return await self._post(f"/v1/videos/{job_id}/quiz/generate")

    async def publish_quiz(self, job_id: str, pass_threshold: float | None = None) -> dict:
        return await self._post(
            f"/v1/videos/{job_id}/quiz/publish", pass_threshold=pass_threshold
        )

    async def get_quiz_analytics(self, job_id: str) -> dict:
        return await self._get(f"/v1/videos/{job_id}/quiz/analytics")

    # --- Component 3: Knowledge gaps -----------------------------------------

    async def list_knowledge_gaps(self, org_id: str) -> list[dict]:
        data = await self._get(f"/v1/orgs/{org_id}/knowledge-gaps")
        return data["gaps"]

    async def remediate_gap(
        self, org_id: str, concept_id: str, prompt: str | None = None
    ) -> dict:
        """Prepare a targeted Simi video to close a specific knowledge gap."""
        return await self._post(
            f"/v1/orgs/{org_id}/knowledge-gaps/{concept_id}/remediate", prompt=prompt
        )


def insights(api_key: str | None = None, *, base_url: str | None = None) -> InsightsClient:
    """Convenience constructor mirroring `lamina.simi(...)`."""
    return InsightsClient(api_key=api_key, base_url=base_url)
