import asyncio
import time

class RateLimiter:
    def __init__(self, rate_per_sec: float):
        self.rate = rate_per_sec
        self.last_called = 0

    async def wait(self):
        now = time.time()
        elapsed = now - self.last_called
        wait_time = max(0, (1 / self.rate) - elapsed)
        if wait_time > 0:
            await asyncio.sleep(wait_time)
        self.last_called = time.time()