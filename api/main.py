"""Simi Insights API entrypoint.

Single FastAPI service that exposes the public Insights API, the internal
artifact webhook, and serves the static viewer + dashboard front ends. Run:

    uvicorn api.main:app --reload

Then open http://localhost:8000/dashboard/ (creator) and the share links it
generates for the viewer experience.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from api.config import get_settings
from api.database import init_db
from api.routers import internal, orgs, public, quiz, sessions, videos

settings = get_settings()

app = FastAPI(title="Simi Insights API", version="0.1.0")

# Embeds and external share pages call the API cross-origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()


app.include_router(internal.router)
app.include_router(videos.router)
app.include_router(sessions.router)
app.include_router(quiz.router)
app.include_router(orgs.router)
app.include_router(public.router)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.get("/")
def root() -> RedirectResponse:
    return RedirectResponse(url="/dashboard/")


_ROOT = Path(__file__).resolve().parent.parent
for _name in ("viewer", "dashboard"):
    _dir = _ROOT / _name
    if _dir.exists():
        app.mount(f"/{_name}", StaticFiles(directory=str(_dir), html=True), name=_name)
