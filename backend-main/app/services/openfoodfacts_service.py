import httpx

async def fetch_product(query: str):
    async with httpx.AsyncClient() as client:
        if query.isdigit():
            url = f"https://world.openfoodfacts.org/api/v0/product/{query}.json"
            res = await client.get(url)
            data = res.json()
            return data.get("product")
        else:
            url = f"https://world.openfoodfacts.org/cgi/search.pl?search_terms={query}&search_simple=1&json=1"
            res = await client.get(url)
            data = res.json()
            products = data.get("products", [])
            return products[0] if products else None