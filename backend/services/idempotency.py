"""Idempotency-Key handling (PRD page 5): same key + body replays; changed body or in-flight -> 409.

Keys are scoped to (owner, operation). The in-flight marker is committed before the handler runs,
so concurrent duplicates race on the primary key and exactly one wins."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from typing import Any, Callable

from ..db import tx, utcnow
from ..errors import AppError


def _hash(body: Any) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def validate_key(key: str | None) -> str:
    if not key:
        raise AppError(422, "IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key header (UUID) is required")
    try:
        return str(uuid.UUID(key))
    except ValueError:
        raise AppError(422, "IDEMPOTENCY_KEY_INVALID", "Idempotency-Key must be a UUID")


def run_idempotent(conn: sqlite3.Connection, user_id: int, operation: str, key: str | None, body: Any,
                   handler: Callable[[], tuple[int, Any]]) -> tuple[int, Any, bool]:
    """Returns (status, payload, replayed)."""
    key = validate_key(key)
    h = _hash(body)
    try:
        with tx(conn):
            conn.execute("INSERT INTO idempotency(user_id, operation, key, request_hash, status, created_at) "
                         "VALUES (?,?,?,?, 'in_flight', ?)", (user_id, operation, key, h, utcnow()))
    except sqlite3.IntegrityError:
        row = conn.execute("SELECT * FROM idempotency WHERE user_id=? AND operation=? AND key=?",
                           (user_id, operation, key)).fetchone()
        if row is None:
            raise AppError(409, "IDEMPOTENCY_CONFLICT", "Retry the request")
        if row["request_hash"] != h:
            raise AppError(409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was used with a different request body")
        if row["status"] == "in_flight":
            raise AppError(409, "IDEMPOTENCY_IN_FLIGHT", "An identical request is still in progress")
        return row["response_status"], json.loads(row["response_json"]), True
    try:
        status, payload = handler()
    except BaseException:
        with tx(conn):
            conn.execute("DELETE FROM idempotency WHERE user_id=? AND operation=? AND key=?", (user_id, operation, key))
        raise
    with tx(conn):
        conn.execute("UPDATE idempotency SET status='completed', response_status=?, response_json=? "
                     "WHERE user_id=? AND operation=? AND key=?",
                     (status, json.dumps(payload, default=str), user_id, operation, key))
    return status, payload, False
