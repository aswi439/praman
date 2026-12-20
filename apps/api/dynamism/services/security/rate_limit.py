"""Thread-safe, dependency-free sliding-window HTTP rate limiter."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int
    bucket: str


class SlidingWindowRateLimiter:
    """In-memory per-(client_ip, bucket) sliding-window limiter."""

    def __init__(self, *, window_seconds: int = 60, max_buckets: int = 10_000) -> None:
        self._window = max(1, int(window_seconds))
        self._max_buckets = max(100, int(max_buckets))
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = {}

    def check(self, client_ip: str, bucket: str, limit: int) -> RateLimitDecision:
        now = time.monotonic()
        cutoff = now - self._window
        safe_limit = max(1, int(limit))
        key = (client_ip or "unknown", bucket)

        with self._lock:
            if len(self._hits) >= self._max_buckets and key not in self._hits:
                # Evict stale entries opportunistically so memory stays bounded.
                stale = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
                for k in stale:
                    self._hits.pop(k, None)
                if len(self._hits) >= self._max_buckets:
                    self._hits.pop(next(iter(self._hits)), None)

            queue = self._hits.get(key)
            if queue is None:
                queue = deque()
                self._hits[key] = queue
            while queue and queue[0] <= cutoff:
                queue.popleft()

            if len(queue) >= safe_limit:
                retry_after = max(1, math.ceil(self._window - (now - queue[0])))
                return RateLimitDecision(
                    allowed=False,
                    limit=safe_limit,
                    remaining=0,
                    retry_after=retry_after,
                    bucket=bucket,
                )

            queue.append(now)
            return RateLimitDecision(
                allowed=True,
                limit=safe_limit,
                remaining=max(0, safe_limit - len(queue)),
                retry_after=0,
                bucket=bucket,
            )

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
