import asyncio
import time


class RateLimiter:
    """Simple rate limiter for API calls."""
    
    def __init__(self, min_interval: float):
        """
        Args:
            min_interval: Minimum seconds between requests
        """
        self.min_interval = min_interval
        self.last_request_time = 0.0
    
    async def wait(self):
        """Wait if necessary to respect rate limit."""
        now = time.time()
        elapsed = now - self.last_request_time
        
        if elapsed < self.min_interval:
            wait_time = self.min_interval - elapsed
            await asyncio.sleep(wait_time)
        
        self.last_request_time = time.time()