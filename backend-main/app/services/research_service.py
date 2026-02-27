import httpx
from app.services.cache_service import ingredient_cache
from app.services.rate_limiter import RateLimiter

scholar_limiter = RateLimiter(1)  # 1 request/sec

async def fetch_research(ingredients):
    results = {}

    async with httpx.AsyncClient(timeout=10) as client:
        for ing in ingredients:

            if ing in ingredient_cache:
                results[ing] = ingredient_cache[ing]
                continue

            await scholar_limiter.wait()

            try:
                scholar_resp = await client.get(
                    "https://api.semanticscholar.org/graph/v1/paper/search",
                    params={"query": ing, "limit": 1}
                )
                data = scholar_resp.json()
            except:
                data = {"error": "API failure"}

            ingredient_cache[ing] = data
            results[ing] = data

    return results