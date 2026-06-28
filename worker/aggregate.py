"""Standalone aggregation worker.

In production the plan runs aggregation as a near-real-time + nightly job that
materializes analytics and concept-gap views. Here it reuses the same pure
functions the API calls and prints a digest, which doubles as a health check.

Usage:
    python -m worker.aggregate            # all orgs
    python -m worker.aggregate demo-org   # one org
"""

from __future__ import annotations

import sys

from sqlalchemy import select

from api.database import SessionLocal, init_db
from api.db_models import Video
from api.services.aggregation import (
    compute_analytics,
    compute_knowledge_gaps,
    compute_quiz_analytics,
)


def run(org_id: str | None = None) -> None:
    init_db()
    db = SessionLocal()
    try:
        stmt = select(Video)
        if org_id:
            stmt = stmt.where(Video.org_id == org_id)
        videos = list(db.scalars(stmt).all())

        print(f"Aggregating {len(videos)} video(s)\n" + "=" * 48)
        for v in videos:
            a = compute_analytics(db, v)
            q = compute_quiz_analytics(db, v)
            print(f"\n[{v.org_id}] {v.title}  ({v.job_id})")
            print(
                f"  views={a.total_views} unique={a.unique_views} "
                f"completion={a.completion_rate:.0%}"
            )
            weak = [s.concept_name for s in a.segments if s.needs_attention]
            if weak:
                print(f"  low-retention segments: {', '.join(weak)}")
            if q.attempts:
                print(
                    f"  quiz: attempts={q.attempts} pass_rate={q.pass_rate:.0%} "
                    f"avg={q.average_score:.0%}"
                )

        orgs = {v.org_id for v in videos}
        for org in sorted(orgs):
            gaps = compute_knowledge_gaps(db, org)
            print(f"\nKnowledge gaps for {org}:" + "\n" + "-" * 48)
            for g in gaps[:10]:
                print(
                    f"  [{g.severity:>10}] {g.concept_name:<34} "
                    f"avg={g.avg_score:.0%} missed_by={g.miss_count}"
                )
    finally:
        db.close()


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
