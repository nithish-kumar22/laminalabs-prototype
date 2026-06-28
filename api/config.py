"""Runtime configuration loaded from environment variables.

Keeps a single source of truth for settings shared across routers and
services. Values fall back to demo-friendly defaults so the service runs
out of the box without any setup.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path


def _load_dotenv() -> None:
    """Minimal .env loader so we avoid an extra dependency for the demo."""
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


class Settings:
    def __init__(self) -> None:
        _load_dotenv()
        self.database_url = os.environ.get("DATABASE_URL", "sqlite:///./insights.db")
        self.api_key = os.environ.get("INSIGHTS_API_KEY", "lamina_live_demo_key")
        self.internal_webhook_secret = os.environ.get(
            "INTERNAL_WEBHOOK_SECRET", "internal_demo_secret"
        )
        self.public_base_url = os.environ.get(
            "PUBLIC_BASE_URL", "http://localhost:8000"
        ).rstrip("/")
        self.simi_studio_url = os.environ.get(
            "SIMI_STUDIO_URL", "https://app.laminalabs.ai/simi"
        ).rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
