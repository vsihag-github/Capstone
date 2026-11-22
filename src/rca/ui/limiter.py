"""A sliding-window rate limiter for one browser session (Track B: rate limiting in the front end)."""

from collections import deque
from collections.abc import Callable


class RateLimiter:
    """At most `limit` actions per `window` seconds. The clock is injected so tests do not wait."""

    def __init__(self, clock: Callable[[], float], limit: int = 10, window: float = 60.0):
        self._clock, self.limit, self.window = clock, limit, window
        self._hits: deque[float] = deque()

    def allow(self) -> bool:
        now = self._clock()
        while self._hits and now - self._hits[0] >= self.window:
            self._hits.popleft()
        if len(self._hits) >= self.limit:
            return False
        self._hits.append(now)
        return True

    def retry_after(self) -> float:
        """Seconds until the next action is allowed (0 if one is allowed now)."""
        now = self._clock()
        live = [hit for hit in self._hits if now - hit < self.window]
        return 0.0 if len(live) < self.limit else self.window - (now - live[0])
