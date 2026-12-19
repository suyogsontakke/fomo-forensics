"""Error contract: {"error":{"code","message","details"},"request_id"} (PRD page 5)."""
from __future__ import annotations

from typing import Any


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict[str, Any] | None = None,
                 headers: dict[str, str] | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}
        self.headers = headers


def not_found(what: str = "Resource") -> AppError:
    # 404 for both absent and other-owner resources: never reveal existence.
    return AppError(404, "NOT_FOUND", f"{what} not found")


def conflict(code: str, message: str, **details: Any) -> AppError:
    return AppError(409, code, message, details)


def error_body(code: str, message: str, details: dict[str, Any] | None, request_id: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}, "request_id": request_id}
