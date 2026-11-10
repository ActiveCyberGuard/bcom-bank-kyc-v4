import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.core.config import get_settings


class SlidingWindowLimiter:
    """In-process limiter. Behind several workers use Nginx limit_req / Redis as well."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


login_limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def login_rate_limit(request: Request) -> None:
    limit = get_settings().login_rate_limit_per_minute
    if not login_limiter.allow(f"login:{client_ip(request)}", limit):
        raise HTTPException(
            429,
            "Too many login attempts. Try again shortly.",
            headers={"Retry-After": "60"},
        )
