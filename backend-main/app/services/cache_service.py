from cachetools import TTLCache

ingredient_cache = TTLCache(maxsize=1000, ttl=86400)