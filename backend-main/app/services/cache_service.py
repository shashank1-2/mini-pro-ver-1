from cachetools import TTLCache

# Ingredient research cache
# Stores OpenAlex results for 24 hours
# Reduces API calls for repeated ingredients across products
ingredient_cache = TTLCache(maxsize=500, ttl=86400)


def get_cache_stats():
    """Return cache statistics."""
    return {
        "ingredient_cache": {
            "size": len(ingredient_cache),
            "max_size": ingredient_cache.maxsize,
            "ttl_seconds": ingredient_cache.ttl
        }
    }


def clear_cache():
    """Clear all caches (useful for testing)."""
    ingredient_cache.clear()