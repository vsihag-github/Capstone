"""Per-session rate limiting: a sliding window per session id, with an injected clock. A session id is never a key or a name."""

from collections import deque
from collections.abc import Callable


class SessionRateLimiter:
    def __init__(self, clock: Callable[[], float], limit: int = 20, window: float = 60.0, max_sessions: int = 1000):
        if limit < 1 or window <= 0:
            raise ValueError("limit and window must be positive")
        self._clock, self.limit, self.window, self.max_sessions = clock, limit, window, max_sessions
        self._hits: dict[str, deque[float]] = {}

    def _live(self, session: str) -> deque[float]:
        hits = self._hits.setdefault(session, deque())
        now = self._clock()
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        return hits

    def allow(self, session: str) -> bool:
        if session not in self._hits and len(self._hits) >= self.max_sessions:  # bounded memory: drop the idlest session
            idlest = min(self._hits, key=lambda s: self._hits[s][-1] if self._hits[s] else float("-inf"))
            del self._hits[idlest]
        hits = self._live(session)
        if len(hits) >= self.limit:
            return False
        hits.append(self._clock())
        return True

    def retry_after(self, session: str) -> float:
        hits = self._live(session)
        return 0.0 if len(hits) < self.limit else self.window - (self._clock() - hits[0])
