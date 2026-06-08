"""Rate limiter for throttling LLM API calls during MIMIC batch processing."""

from __future__ import annotations

import time
from collections import deque


class SyncRateLimiter:
    """Token-bucket rate limiter for synchronous processing.

    Enforces a maximum number of operations per minute by sleeping
    when the rate would be exceeded.
    """

    def __init__(self, rate_per_minute: int = 30):
        self.rate_per_minute = rate_per_minute
        self._window_seconds = 60.0
        self._timestamps: deque[float] = deque()

    def acquire(self) -> None:
        """Block until a token is available within the rate limit."""
        now = time.monotonic()

        # Remove timestamps outside the window
        while self._timestamps and (now - self._timestamps[0]) > self._window_seconds:
            self._timestamps.popleft()

        # If at capacity, sleep until the oldest timestamp expires
        if len(self._timestamps) >= self.rate_per_minute:
            sleep_time = self._window_seconds - (now - self._timestamps[0])
            if sleep_time > 0:
                time.sleep(sleep_time)
            self._timestamps.popleft()

        self._timestamps.append(time.monotonic())

    def try_acquire(self) -> bool:
        """Non-blocking check. Returns True if a token is available."""
        now = time.monotonic()
        while self._timestamps and (now - self._timestamps[0]) > self._window_seconds:
            self._timestamps.popleft()

        if len(self._timestamps) < self.rate_per_minute:
            self._timestamps.append(now)
            return True
        return False
