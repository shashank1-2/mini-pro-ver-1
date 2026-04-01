import httpx
from urllib.parse import quote
from typing import Optional, Dict


async def fetch_product(query: str) -> Optional[Dict]:
    """
    Fetch product from Open Food Facts by barcode or name.
    
    Args:
        query: Barcode (numeric) or product name (text)
    
    Returns:
        Product dict or None if not found
    """
    query = query.strip()
    
    if not query:
        print("[OFF] Empty query received")
        return None
    
    timeout = httpx.Timeout(15.0, connect=5.0)
    
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            if query.isdigit():
                # Barcode search
                print(f"[OFF] Searching by barcode: {query}")
                url = f"https://world.openfoodfacts.org/api/v0/product/{query}.json"
                
                response = await client.get(url)
                response.raise_for_status()
                
                data = response.json()
                
                if data.get("status") == 1:
                    return data.get("product")
                else:
                    print(f"[OFF] Product not found for barcode: {query}")
                    return None
            
            else:
                # Text search
                print(f"[OFF] Searching by name: {query}")
                encoded_query = quote(query)
                url = (
                    f"https://world.openfoodfacts.org/cgi/search.pl"
                    f"?search_terms={encoded_query}"
                    f"&search_simple=1&action=process&json=1&page_size=1"
                )
                
                response = await client.get(url)
                response.raise_for_status()
                
                data = response.json()
                products = data.get("products", [])
                
                if products:
                    return products[0]
                else:
                    print(f"[OFF] No products found for: {query}")
                    return None
    
    except httpx.ReadTimeout:
        print("[OFF] Request timed out")
        return None
    
    except httpx.ConnectTimeout:
        print("[OFF] Connection timed out")
        return None
    
    except httpx.HTTPStatusError as e:
        print(f"[OFF] HTTP error: {e.response.status_code}")
        return None
    
    except httpx.RequestError as e:
        print(f"[OFF] Request error: {e}")
        return None
    
    except Exception as e:
        print(f"[OFF] Unexpected error: {e}")
        return None