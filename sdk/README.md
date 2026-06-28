# lamina-insights (SDK)

Comprehension and analytics extension for the Lamina SDK. Sits alongside
`lamina-sdk` so an agent builder can read back how their generated videos
actually performed.

## Install

```bash
pip install lamina-insights
```

## Usage

```python
import asyncio
from lamina_insights import insights


async def main():
    async with insights(api_key="lamina_live_your_key") as client:
        # Component 1 — viewer analytics
        analytics = await client.get_analytics("job_123")
        print(analytics["completion_rate"])

        # Component 2 — knowledge checks
        quiz = await client.get_quiz("job_123")

        # Component 3 — knowledge gaps across a team
        gaps = await client.list_knowledge_gaps("acme-org")
        worst = gaps[0]
        plan = await client.remediate_gap("acme-org", worst["concept_id"])
        print(plan["studio_url"])


asyncio.run(main())
```

Set `LAMINA_BASE_URL=http://localhost:8000` to point at a local Insights
service during development.
