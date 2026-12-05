"""A tiny in-memory rate limit per IP address, to protect the free tiers (Render CPU, Mistral, Gemini).

"Sliding window": an IP may make `limit` requests in any `window_s` seconds. Kept in RAM only, reset on restart.
The IP is never stored as-is: we keep a keyed hash (the key is random and changes on every restart), and the
entry is deleted once its requests are older than the window. IPs are never logged.
"""
import hashlib
import hmac
import secrets
import time
from collections import deque


class RateLimiter:
    MAX_KEYS = 10_000  # if this many IPs are tracked at once, clean out the expired ones

    def __init__(self, limit: int = 10, window_s: float = 600, clock=time.monotonic):
        self.limit, self.window_s, self.clock = limit, window_s, clock
        self._hits: dict[str, deque] = {}
        self._key = secrets.token_bytes(16)

    def _id(self, ip: str) -> str:
        return hmac.new(self._key, ip.encode(), hashlib.sha256).hexdigest()[:24]

    def _expire(self, hits: deque, now: float) -> None:
        while hits and hits[0] <= now - self.window_s:
            hits.popleft()

    def allow(self, ip: str) -> bool:
        """Count one request. False if this IP already used its `limit` requests in the window."""
        now, key = self.clock(), self._id(ip)
        if len(self._hits) >= self.MAX_KEYS:
            for k in list(self._hits):
                self._expire(self._hits[k], now)
                if not self._hits[k]:
                    del self._hits[k]
        hits = self._hits.setdefault(key, deque())
        self._expire(hits, now)
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True

    def retry_after(self, ip: str) -> int:
        """Seconds until this IP may try again (for the Retry-After header)."""
        hits = self._hits.get(self._id(ip))
        if not hits:
            return 0
        return max(1, int(hits[0] + self.window_s - self.clock()) + 1)

    def reset(self) -> None:
        self._hits.clear()
