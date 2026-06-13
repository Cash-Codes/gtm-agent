"""A cheap in-memory rate limit for the public demo - just enough to stop the
credit-spending endpoints (POST /runs, /runs/{id}/score) from being drained.

Per-IP sliding window + a global hourly ceiling. In-memory, so it's per Cloud Run
instance (fine with a low --max-instances). It is NOT a substitute for spend-capped
keys - it's the second fence, not the first.
"""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.config import settings

_ip_hits: dict[str, deque] = defaultdict(deque)
_global_hits: deque = deque()


def _prune(dq: deque, window: float, now: float) -> None:
    while dq and dq[0] <= now - window:
        dq.popleft()


def _client_ip(request: Request) -> str:
    # Cloud Run puts the real client IP first in x-forwarded-for
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def rate_limit(request: Request) -> None:
    if settings.rate_limit_per_min <= 0:
        return
    now = time.monotonic()

    ip_dq = _ip_hits[_client_ip(request)]
    _prune(ip_dq, 60, now)
    if len(ip_dq) >= settings.rate_limit_per_min:
        raise HTTPException(status_code=429, detail="Too many requests - slow down a moment.")

    _prune(_global_hits, 3600, now)
    if len(_global_hits) >= settings.global_limit_per_hour:
        raise HTTPException(status_code=429, detail="Demo hourly limit reached - try again later.")

    ip_dq.append(now)
    _global_hits.append(now)
