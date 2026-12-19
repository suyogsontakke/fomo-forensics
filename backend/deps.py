"""Request dependencies: per-request DB connection, analyst authentication, rate limiting."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Iterator

from fastapi import Depends, Request

from .config import Settings
from .db import connect
from .errors import AppError
from .passports import PassportEnv
from .services import auth_service
from .services.run_service import RunEnv


def settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def conn_dep(request: Request) -> Iterator:
    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def run_env_dep(request: Request) -> RunEnv:
    s: Settings = request.app.state.settings
    return RunEnv(db_path=s.db_path, penv=PassportEnv.from_settings(s), timeout_s=s.RUN_TIMEOUT_SECONDS,
                  options=dict(request.app.state.run_options), reference_pack=s.reference_pack)


def penv_dep(request: Request) -> PassportEnv:
    return PassportEnv.from_settings(request.app.state.settings)


def current_user(request: Request, conn=Depends(conn_dep), settings: Settings = Depends(settings_dep)) -> dict:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise AppError(401, "AUTH_REQUIRED", "Sign in required", headers={"WWW-Authenticate": "Bearer"})
    return auth_service.authenticate(conn, settings, token.strip())


class RateLimiter:
    """In-memory sliding window per client IP and route group (single local worker)."""

    def __init__(self, window_s: float):
        self.window = window_s

    def __call__(self, request: Request) -> None:
        state = request.app.state
        if not hasattr(state, "rate_hits"):
            state.rate_hits = defaultdict(deque)
        key = f"{request.client.host if request.client else '?'}:{request.url.path}"
        now = time.monotonic()
        q = state.rate_hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= request.app.state.auth_rate_limit:
            retry = int(self.window - (now - q[0])) + 1
            raise AppError(429, "RATE_LIMITED", "Too many attempts; slow down", {"retry_after_s": retry},
                           headers={"Retry-After": str(retry)})
        q.append(now)


auth_rate_limit = RateLimiter(window_s=60)  # limit: app.state.auth_rate_limit (10/min per IP and route)
