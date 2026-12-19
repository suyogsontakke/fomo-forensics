"""Analyst identity: invite registration, Argon2 hashes, revocable 1-hour HS256 sessions.

Deliberately separate from agent passports (Ed25519, passports/ package)."""
from __future__ import annotations

import hmac
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from ..config import Settings
from ..db import tx, utcnow
from ..errors import AppError

ACCESS_TTL_SECONDS = 3600
JWT_ALG = "HS256"
JWT_AUD = "fomo-analyst"
_ph = PasswordHasher()
# Equalise timing for unknown usernames.
_DUMMY_HASH = _ph.hash("fomo-timing-equaliser-not-a-password")


def register(conn: sqlite3.Connection, settings: Settings, username: str, password: str, invite_code: str | None = None) -> dict:
    if not settings.ENABLE_REGISTRATION:
        raise AppError(403, "REGISTRATION_DISABLED", "Registration is disabled")
    if invite_code is not None and not hmac.compare_digest(invite_code.encode(), settings.INVITE_CODE.encode()):
        raise AppError(403, "INVALID_INVITE", "Invite code is not valid")
    pw_hash = _ph.hash(password)
    try:
        with tx(conn):
            cur = conn.execute("INSERT INTO users(username, password_hash, created_at) VALUES (?,?,?)",
                               (username, pw_hash, utcnow()))
    except sqlite3.IntegrityError:
        raise AppError(409, "USERNAME_TAKEN", "Username is already registered")
    return {"id": cur.lastrowid, "username": username}


def _issue_token(conn: sqlite3.Connection, settings: Settings, user_id: int) -> dict:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(seconds=ACCESS_TTL_SECONDS)
    jti = uuid.uuid4().hex
    token = jwt.encode({"sub": str(user_id), "jti": jti, "aud": JWT_AUD, "iat": int(now.timestamp()),
                        "exp": int(exp.timestamp())}, settings.JWT_SECRET, algorithm=JWT_ALG)
    with tx(conn):
        conn.execute("INSERT INTO sessions(jti, user_id, issued_at, expires_at) VALUES (?,?,?,?)",
                     (jti, user_id, now.isoformat(), exp.isoformat()))
    return {"access_token": token, "token_type": "bearer", "expires_in": ACCESS_TTL_SECONDS}


def login(conn: sqlite3.Connection, settings: Settings, username: str, password: str) -> dict:
    row = conn.execute("SELECT id, username, password_hash FROM users WHERE username = ?", (username,)).fetchone()
    try:
        _ph.verify(row["password_hash"] if row else _DUMMY_HASH, password)
        ok = row is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        ok = False
    if not ok:
        raise AppError(401, "INVALID_CREDENTIALS", "Username or password is incorrect")
    return _issue_token(conn, settings, row["id"])


def demo_login(conn: sqlite3.Connection, settings: Settings, renv) -> dict:
    from . import records, run_service
    row = conn.execute("SELECT id FROM users WHERE username = 'demo_analyst'").fetchone()
    if row is None:
        pw_hash = _ph.hash(uuid.uuid4().hex + uuid.uuid4().hex)
        with tx(conn):
            cur = conn.execute("INSERT INTO users(username, password_hash, created_at) VALUES (?,?,?)",
                               ("demo_analyst", pw_hash, utcnow()))
            uid = cur.lastrowid
    else:
        uid = row["id"]
    case = conn.execute("SELECT * FROM cases WHERE owner_id=? ORDER BY id LIMIT 1", (uid,)).fetchone()
    if case is None:
        created = records.create_case(conn, uid, "shared_payment_hub", 42)
        case = records.get_case(conn, created["case_id"], uid)
        run = run_service.start_investigation(
            conn, renv, case, "W-H", "2026-03-14T12:00:00Z", "2026-03-14T18:00:00Z", 1
        )
        run_service.wait(run["run_id"])
    return {**_issue_token(conn, settings, uid), "case_id": case["id"]}


def authenticate(conn: sqlite3.Connection, settings: Settings, token: str) -> dict:
    try:
        claims = jwt.decode(token, settings.JWT_SECRET, algorithms=[JWT_ALG], audience=JWT_AUD,
                            options={"require": ["sub", "jti", "exp", "iat", "aud"]})
    except jwt.PyJWTError:
        raise AppError(401, "INVALID_TOKEN", "Session is invalid or expired")
    row = conn.execute(
        "SELECT s.jti, s.revoked_at, s.expires_at, u.id, u.username FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.jti = ?", (claims["jti"],)).fetchone()
    if row is None or row["revoked_at"] is not None or str(row["id"]) != claims["sub"]:
        raise AppError(401, "SESSION_REVOKED", "Session is no longer valid")
    if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
        raise AppError(401, "INVALID_TOKEN", "Session is invalid or expired")
    return {"id": row["id"], "username": row["username"], "jti": row["jti"]}


def logout(conn: sqlite3.Connection, jti: str) -> None:
    with tx(conn):
        conn.execute("UPDATE sessions SET revoked_at = ? WHERE jti = ? AND revoked_at IS NULL", (utcnow(), jti))
