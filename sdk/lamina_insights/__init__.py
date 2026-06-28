"""lamina-insights: comprehension + analytics extension for the Lamina SDK.

Mirrors the async-first style of `lamina-sdk` so an agent builder who already
uses `from lamina import simi` can add comprehension data with a parallel
client:

    from lamina_insights import insights

    async with insights(api_key="lamina_live_...") as client:
        analytics = await client.get_analytics("job_123")
        gaps = await client.list_knowledge_gaps("acme-org")
"""

from lamina_insights.client import InsightsClient, insights

__all__ = ["InsightsClient", "insights"]
