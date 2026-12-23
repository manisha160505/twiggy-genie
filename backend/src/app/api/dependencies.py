"""Who is calling, and how often."""

import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import Depends, Request

from app.core.exceptions import DomainError
from app.services import auth

COOKIE = "twiggy_session"


async def current_user(request: Request) -> dict:
    """The browser sends an httpOnly cookie. Scripts and evals send a bearer token."""
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else request.cookies.get(COOKIE)
    user = await auth.user_for_token(token) if token else None
    if user is None:
        raise DomainError("NOT_LOGGED_IN", "Log in to continue.", 401)
    return user


CurrentUser = Annotated[dict, Depends(current_user)]

_hits: dict[str, deque[float]] = defaultdict(deque)


def throttle(key: str, limit: int, seconds: int) -> None:
    """In-memory limit per process. Enough to slow password guessing on a single instance."""
    now, hits = time.monotonic(), _hits[key]
    while hits and hits[0] < now - seconds:
        hits.popleft()
    if len(hits) >= limit:
        raise DomainError("SLOW_DOWN", "Too many attempts. Wait a minute and try again.", 429)
    hits.append(now)
    if len(_hits) > 10_000:
        for stale in [k for k, v in _hits.items() if not v or v[-1] < now - 3600]:
            del _hits[stale]
