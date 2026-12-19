"""Registry reads and verification. Signature validity and current eligibility are reported separately:
a historical credential can verify cryptographically while being denied for any new tool request."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization

from . import AGENTS, ALGORITHM, PassportEnv

REQUIRED = ["iss", "aud", "sub", "passport_id", "revision", "jti", "role", "team", "capabilities", "mode",
            "policy_version", "engine_revision", "iat", "exp"]


class SignatureError(Exception):
    def __init__(self, reason_code: str, message: str):
        super().__init__(message)
        self.reason_code = reason_code


def public_key(conn: sqlite3.Connection, kid: str):
    row = conn.execute("SELECT public_key_pem FROM passport_keys WHERE kid=?", (kid,)).fetchone()
    if row is None:
        return None
    return serialization.load_pem_public_key(row["public_key_pem"].encode())


def verify_signature(conn: sqlite3.Connection, env: PassportEnv, token: str) -> dict[str, Any]:
    """Cryptographic + structural check only (expiry is an eligibility question)."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        raise SignatureError("MALFORMED", "Not a compact JWS")
    if header.get("alg") != ALGORITHM:
        raise SignatureError("ALGORITHM_NOT_ALLOWED", f"Algorithm {header.get('alg')!r} is not allowed")
    key = public_key(conn, str(header.get("kid", "")))
    if key is None:
        raise SignatureError("UNKNOWN_KEY", "Signing key is not trusted")
    try:
        claims = jwt.decode(token, key, algorithms=[ALGORITHM], audience=env.audience, issuer=env.issuer,
                            options={"require": REQUIRED, "verify_exp": False})
    except jwt.InvalidAudienceError:
        raise SignatureError("WRONG_AUDIENCE", "Audience mismatch")
    except jwt.InvalidIssuerError:
        raise SignatureError("WRONG_ISSUER", "Issuer mismatch")
    except jwt.MissingRequiredClaimError as e:
        raise SignatureError("MISSING_CLAIM", str(e))
    except jwt.InvalidSignatureError:
        raise SignatureError("BAD_SIGNATURE", "Signature does not verify")
    except jwt.PyJWTError as e:
        raise SignatureError("MALFORMED", str(e))
    return claims


def eligibility(conn: sqlite3.Connection, env: PassportEnv, claims: dict[str, Any],
                now: datetime | None = None) -> tuple[bool, str, str]:
    """(authorized, status, reason_code) against the CURRENT registry and policy."""
    now = now or datetime.now(timezone.utc)
    row = conn.execute("SELECT status FROM agent_passports WHERE passport_id=? AND revision=?",
                       (claims.get("passport_id"), claims.get("revision"))).fetchone()
    agent = AGENTS.get(str(claims.get("sub")))
    if row is None or agent is None or agent["passport_id"] != claims.get("passport_id"):
        return False, "unknown", "UNKNOWN_PASSPORT"
    if row["status"] == "revoked":
        return False, "revoked", "REVOKED"
    if row["status"] == "superseded":
        return False, "superseded", "STALE_REVISION"
    if int(claims["exp"]) <= int(now.timestamp()):
        return False, "expired", "EXPIRED"
    if claims.get("policy_version") != env.policy_version:
        return False, "policy_mismatch", "POLICY_MISMATCH"
    if claims.get("role") != agent["role"]:
        return False, "role_mismatch", "ROLE_MISMATCH"
    return True, "active", "ACTIVE"


def verify(conn: sqlite3.Connection, env: PassportEnv, token: str) -> dict[str, Any]:
    checked_at = datetime.now(timezone.utc).isoformat()
    try:
        claims = verify_signature(conn, env, token)
    except SignatureError as e:
        return {"signature_valid": False, "authorized": False, "status": "invalid", "reason_code": e.reason_code,
                "checked_at": checked_at, "claims": None}
    authorized, status, reason = eligibility(conn, env, claims)
    return {"signature_valid": True, "authorized": authorized, "status": status, "reason_code": reason,
            "checked_at": checked_at, "claims": claims}


def agent_passport(conn: sqlite3.Connection, env: PassportEnv, agent_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM agent_passports WHERE agent_id=? ORDER BY revision DESC LIMIT 1",
                       (agent_id,)).fetchone()
    if row is None:
        return None
    claims = json.loads(row["claims_json"])
    result = verify(conn, env, row["jws"])
    history = [dict(r) for r in conn.execute(
        "SELECT passport_id, revision, status, issued_at, expires_at, revoked_at, kid FROM agent_passports "
        "WHERE agent_id=? ORDER BY revision", (agent_id,))]
    return {"passport_id": row["passport_id"], "revision": row["revision"], "status": row["status"],
            "kid": row["kid"], "issued_at": row["issued_at"], "expires_at": row["expires_at"],
            "revoked_at": row["revoked_at"], "claims": claims, "signed_jws": row["jws"],
            "eligibility": {k: result[k] for k in ("signature_valid", "authorized", "status", "reason_code", "checked_at")},
            "history": history}


def registry_healthy(conn: sqlite3.Connection, env: PassportEnv) -> tuple[bool, str]:
    rows = conn.execute("SELECT agent_id, kid FROM agent_passports WHERE status='active'").fetchall()
    if {r["agent_id"] for r in rows} != set(AGENTS):
        return False, "not all four agents hold an active passport (run: python -m backend.passports init)"
    key = conn.execute("SELECT kid FROM passport_keys WHERE retired_at IS NULL").fetchone()
    if key is None or not (env.key_dir / f"{key['kid']}.pem").exists():
        return False, "active signing key missing from PASSPORT_KEY_DIR"
    return True, "ok"
