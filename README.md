<img width="1493" height="766" alt="Screenshot 2026-06-28 at 6 54 03 AM" src="https://github.com/user-attachments/assets/3f4df79c-47bb-49f5-9dfa-539f6ce7af89" />
<img width="1512" height="783" alt="Screenshot 2026-06-28 at 6 56 20 AM" src="https://github.com/user-attachments/assets/153bcf4c-b65a-4125-862c-9e8316e046de" />
<img width="1512" height="776" alt="Screenshot 2026-06-28 at 6 54 34 AM" src="https://github.com/user-attachments/assets/05372812-09b3-42af-9692-578114a0436a" />



# Simi Insights

A comprehension and retention layer for Simi videos. Simi makes great
whiteboard explainers in seconds, but once a video is shared it has no idea
whether it worked. Simi Insights closes that loop with three components that
build on each other:

1. **Video Analytics** — completion rate, drop-off timestamps, and rewatch
   hotspots, mapped to the specific concept playing at each second.
2. **Auto-Generated Knowledge Checks** — 3–5 quiz questions extracted from the
   video's own concept map, attachable to the share link.
3. **Knowledge Gap Dashboard** — a team view that ranks the concepts learners
   consistently miss and offers one-click targeted regeneration.

This repo is a working, self-contained implementation of all three, plus an
SDK extension. It runs on SQLite with zero external services.

## Architecture

```
lamina-insights/
├── api/            FastAPI service: public API + internal artifact webhook
│   ├── routers/    videos, sessions, quiz, orgs, public, internal
│   └── services/   quizgen, aggregation, ingest, mockdata
├── worker/         standalone aggregation job (reuses api.services)
├── viewer/         share/embed player: tracker.js + post-video quiz overlay
├── dashboard/      creator analytics, quiz editor, knowledge gap dashboard
├── sdk/            lamina-insights: async client mirroring lamina-sdk
├── shared/schemas/ Pydantic contracts shared by API and SDK
└── infra/          optional Postgres + Redis compose
```

The data layer mirrors the plan: `Video → ScriptArtifact (concepts + segments)
→ ShareLink → ViewerSession → PlaybackEvent`, plus `Quiz → QuizQuestion →
QuizAttempt`. Knowledge gaps are aggregated from quiz attempts per concept.

### How it connects to Simi

The only new dependency on the existing pipeline is one webhook. When a Simi
job completes, the generation service posts its structured script and concept
map to:

```
POST /internal/videos/{job_id}/artifact
```

That single call creates the video record, stores the timestamp→concept
mapping that powers drop-off analytics, and auto-generates a draft quiz. Quiz
generation runs on the structured concept map (each concept carries its
`key_claim` — the "therefore" the video argues for), not a video transcript,
which is what makes this cheap for Simi and hard for footage-based competitors.

## Quick start

```bash
cd lamina-insights
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m scripts.seed          # 3 B2B demo videos + simulated viewers
uvicorn api.main:app --reload
```

Then open:

- Creator dashboard: http://localhost:8000/dashboard/
- A viewer/share page is reachable from the dashboard via "Open viewer"
- API docs: http://localhost:8000/docs

The seeded data deliberately includes a drop-off cliff and a failed concept in
each video, so the "Fix this section" button and the Knowledge Gap Dashboard
have something real to surface.

Default credentials (override in `.env`):

- Creator API key: `lamina_live_demo_key`
- Internal webhook secret: `internal_demo_secret`

## The loop in action

1. A pet daycare generates "Dog Vaccination Schedule for New Clients".
2. Simi posts the concept map; a draft quiz appears in the dashboard.
3. The creator publishes the quiz and shares the link with clients.
4. Viewers watch; the tracker beacons retention and rewatch events; quiz
   attempts record per-concept comprehension.
5. The Insights tab shows most viewers drop off on "Why boosters are needed" —
   "Fix this section" deep-links back into Simi to regenerate just that part.
6. The Knowledge Gap Dashboard ranks "Why boosters are needed" as needs-work
   across all viewers; "Fix this gap" prepares a targeted 45-second deep dive.

## Worker

```bash
python -m worker.aggregate            # digest for all orgs
python -m worker.aggregate demo-org   # one org
```

## SDK

See [sdk/README.md](sdk/README.md). Mirrors `lamina-sdk`'s async style:

```python
from lamina_insights import insights

async with insights(api_key="lamina_live_...") as client:
    analytics = await client.get_analytics("job_123")
    gaps = await client.list_knowledge_gaps("acme-org")
```

## Configuration

Copy `.env.example` to `.env` to override the database URL, API key, internal
secret, public base URL, or Simi studio URL.
