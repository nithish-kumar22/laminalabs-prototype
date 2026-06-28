"""End-to-end SDK demo against a locally running Insights service.

Prereqs:
    uvicorn api.main:app          # in another terminal
    python -m scripts.seed        # populate demo data

Run:
    LAMINA_BASE_URL=http://localhost:8000 \
    LAMINA_API_KEY=lamina_live_demo_key \
    python sdk/example.py
"""

from __future__ import annotations

import asyncio

from lamina_insights import insights


async def main() -> None:
    async with insights() as client:  # uses LAMINA_API_KEY + LAMINA_BASE_URL
        videos = await client.list_videos("demo-org")
        print(f"{len(videos)} videos\n")

        for v in videos:
            a = await client.get_analytics(v["job_id"])
            weak = [s["concept_name"] for s in a["segments"] if s["needs_attention"]]
            print(f"- {v['title']}")
            print(
                f"    completion={a['completion_rate']:.0%} "
                f"views={a['total_views']} drop-offs at: {', '.join(weak) or 'none'}"
            )

        print("\nTop knowledge gaps for demo-org:")
        gaps = await client.list_knowledge_gaps("demo-org")
        for g in gaps[:3]:
            print(f"  [{g['severity']}] {g['concept_name']} — avg {g['avg_score']:.0%}")

        if gaps:
            plan = await client.remediate_gap("demo-org", gaps[0]["concept_id"])
            print(f"\nRemediation prompt:\n  {plan['prompt']}")


if __name__ == "__main__":
    asyncio.run(main())
