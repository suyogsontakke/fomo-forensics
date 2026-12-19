"""FOMO — Forensic Observation through Multi-agent Oversight. FastAPI application factory."""
from __future__ import annotations

import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import APP_NAME, ENGINE_REVISION, REPO_ROOT, Settings, get_settings
from .db import connect, migrate
from .errors import AppError, error_body
from .passports import PassportEnv
from .passports.registry import registry_healthy
from .routes import agents, auth, benchmarks, cases, evaluation
from .deps import conn_dep, run_env_dep, settings_dep
from .services import auth_service, run_service

log = logging.getLogger("fomo")
DIST = REPO_ROOT / "frontend" / "dist"
_REQ_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
SPA_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
           "font-src 'self'; connect-src 'self'; frame-src 'self' blob:; object-src 'none'; base-uri 'none'; "
           "frame-ancestors 'none'")


def create_app(settings: Settings | None = None, *, run_options: dict | None = None, check_config: bool = True) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        problems = settings.problems()
        if check_config and problems:
            raise RuntimeError("Refusing to start: " + "; ".join(problems))
        conn = connect(settings.db_path)
        try:
            migrate(conn)
            n = run_service.reconcile(conn)
            if n:
                log.warning("recovered %d interrupted run(s)", n)
        finally:
            conn.close()
        yield
        run_service.shutdown()

    docs = settings.ENABLE_DOCS
    app = FastAPI(title=APP_NAME, version="1.2.0", lifespan=lifespan, docs_url="/docs" if docs else None,
                  redoc_url=None, openapi_url="/openapi.json" if docs else None,
                  description="Agentic investigation workspace over fictional transfers. API v1.2 (25 operations).")
    app.state.settings = settings
    app.state.run_options = run_options or {}
    app.state.auth_rate_limit = 10

    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type",
                                                                     "Idempotency-Key", "X-Request-ID"],
                       expose_headers=["X-Request-ID", "X-Report-SHA256", "Idempotent-Replayed"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id", "")
        rid = rid if _REQ_ID.match(rid) else uuid.uuid4().hex
        request.state.request_id = rid
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > settings.MAX_BODY_BYTES:
            resp = JSONResponse(error_body("PAYLOAD_TOO_LARGE", "Request body is too large",
                                           {"max_bytes": settings.MAX_BODY_BYTES}, rid), status_code=413)
        else:
            resp = await call_next(request)
        resp.headers["X-Request-ID"] = rid
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        if not request.url.path.startswith(("/docs", "/openapi.json")):
            resp.headers.setdefault("X-Frame-Options", "DENY")
        return resp

    def _rid(request: Request) -> str:
        return getattr(request.state, "request_id", uuid.uuid4().hex)

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError):
        return JSONResponse(error_body(exc.code, exc.message, exc.details, _rid(request)), status_code=exc.status,
                            headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = {"fields": [{"loc": [str(x) for x in e["loc"]], "msg": e["msg"]} for e in exc.errors()][:20]}
        return JSONResponse(error_body("VALIDATION_ERROR", "Request is invalid", details, _rid(request)), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "HTTP_ERROR")
        msg = "Not found" if exc.status_code == 404 else str(exc.detail)
        return JSONResponse(error_body(code, msg, {}, _rid(request)), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("unhandled error")
        return JSONResponse(error_body("INTERNAL_ERROR", "Unexpected server error", {}, _rid(request)), status_code=500)

    for r in (auth.router, cases.router, evaluation.router, benchmarks.router, agents.router):
        app.include_router(r, prefix="/api")

    @app.post("/api/demo", tags=["auth"], include_in_schema=False)
    def demo(conn=Depends(conn_dep), settings=Depends(settings_dep), renv=Depends(run_env_dep)):
        return auth_service.demo_login(conn, settings, renv)

    @app.get("/health", tags=["health"])
    def health():
        checks = {}
        try:
            conn = connect(settings.db_path)
            try:
                conn.execute("SELECT count(*) FROM schema_migrations").fetchone()
                checks["database"] = {"ok": True}
                ok, msg = registry_healthy(conn, PassportEnv.from_settings(settings))
                checks["registry"] = {"ok": ok, "detail": msg}
            finally:
                conn.close()
        except Exception:
            checks["database"] = {"ok": False, "detail": "database unavailable"}
            checks.setdefault("registry", {"ok": False, "detail": "database unavailable"})
        try:
            from .workflow import GRAPHS
            checks["engine"] = {"ok": set(GRAPHS) == {"full", "baseline"}, "revision": ENGINE_REVISION}
        except Exception:
            checks["engine"] = {"ok": False, "detail": "engine failed to load"}
        healthy = all(c["ok"] for c in checks.values())
        return JSONResponse({"status": "ok" if healthy else "unhealthy", "product": "FOMO", "demo": True, "checks": checks},
                            status_code=200 if healthy else 503)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_unknown(rest: str):
        raise AppError(404, "NOT_FOUND", "Unknown API route")

    if DIST.exists():
        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            target = (DIST / full_path).resolve()
            if full_path and target.is_file() and DIST.resolve() in target.parents:
                immutable = full_path.startswith("assets/")  # content-hashed build output
                return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"} if immutable else None)
            if full_path.split("/", 1)[0] in {"docs", "redoc", "openapi.json"}:
                raise AppError(404, "NOT_FOUND", "API documentation is disabled")
            if full_path.startswith("assets/") or "." in full_path.rsplit("/", 1)[-1]:
                # A missing file (e.g. a chunk from an older build) is a real 404, never the HTML shell.
                raise AppError(404, "NOT_FOUND", "Static file not found")
            return FileResponse(DIST / "index.html", headers={"Content-Security-Policy": SPA_CSP,
                                                               "Cache-Control": "no-cache"})
    return app


app = create_app()
