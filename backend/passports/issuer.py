"""Operator-side issuance: key generation, issue, rotate, revoke. Never reachable from the browser."""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ..config import ENGINE_REVISION
from ..db import tx, utcnow
from . import AGENTS, ALGORITHM, MODE, TEAM, PassportEnv


class IssuerError(RuntimeError):
    pass


def _key_path(env: PassportEnv, kid: str):
    return env.key_dir / f"{kid}.pem"


def generate_key(conn: sqlite3.Connection, env: PassportEnv) -> str:
    env.key_dir.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    kid = f"fomo-ed25519-{uuid.uuid4().hex[:12]}"
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    path = _key_path(env, kid)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(pem)
    pub = key.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    with tx(conn):
        conn.execute("UPDATE passport_keys SET retired_at=? WHERE retired_at IS NULL", (utcnow(),))
        conn.execute("INSERT INTO passport_keys(kid, public_key_pem, created_at) VALUES (?,?,?)", (kid, pub, utcnow()))
    return kid


def active_signing_key(conn: sqlite3.Connection, env: PassportEnv) -> tuple[str, Ed25519PrivateKey]:
    row = conn.execute("SELECT kid FROM passport_keys WHERE retired_at IS NULL").fetchone()
    if row is None:
        raise IssuerError("No active signing key. Run: python -m backend.passports init")
    path = _key_path(env, row["kid"])
    if not path.exists():
        raise IssuerError(f"Private key for {row['kid']} is missing from PASSPORT_KEY_DIR")
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise IssuerError("Signing key is not Ed25519")
    return row["kid"], key


def issue(conn: sqlite3.Connection, env: PassportEnv, agent_id: str, *, now: datetime | None = None,
          ttl: timedelta | None = None) -> dict:
    if agent_id not in AGENTS:
        raise IssuerError(f"Unknown agent {agent_id!r}")
    a = AGENTS[agent_id]
    kid, key = active_signing_key(conn, env)
    now = now or datetime.now(timezone.utc)
    exp = now + (ttl if ttl is not None else timedelta(days=env.ttl_days))
    with tx(conn):
        rev = (conn.execute("SELECT max(revision) FROM agent_passports WHERE passport_id=?",
                            (a["passport_id"],)).fetchone()[0] or 0) + 1
        claims = {"iss": env.issuer, "aud": env.audience, "sub": agent_id, "passport_id": a["passport_id"],
                  "revision": rev, "jti": uuid.uuid4().hex, "role": a["role"], "team": TEAM,
                  "capabilities": list(a["capabilities"]), "mode": MODE, "policy_version": env.policy_version,
                  "engine_revision": ENGINE_REVISION, "iat": int(now.timestamp()), "exp": int(exp.timestamp())}
        token = jwt.encode(claims, key, algorithm=ALGORITHM, headers={"kid": kid, "typ": "JWT"})
        conn.execute("UPDATE agent_passports SET status='superseded' WHERE agent_id=? AND status='active'", (agent_id,))
        conn.execute("INSERT INTO agent_passports(passport_id, revision, agent_id, kid, jws, claims_json, status, "
                     "issued_at, expires_at) VALUES (?,?,?,?,?,?, 'active', ?, ?)",
                     (a["passport_id"], rev, agent_id, kid, token, json.dumps(claims, sort_keys=True),
                      now.isoformat(), exp.isoformat()))
    return {"agent_id": agent_id, "passport_id": a["passport_id"], "revision": rev, "kid": kid, "expires_at": exp.isoformat()}


def revoke(conn: sqlite3.Connection, agent_id: str) -> dict:
    with tx(conn):
        cur = conn.execute("UPDATE agent_passports SET status='revoked', revoked_at=? WHERE agent_id=? AND status='active'",
                           (utcnow(), agent_id))
    if cur.rowcount == 0:
        raise IssuerError(f"No active passport for {agent_id!r}")
    return {"agent_id": agent_id, "revoked": True}


def rotate(conn: sqlite3.Connection, env: PassportEnv, agent_id: str, new_key: bool = False) -> dict:
    """New revision for an agent (optionally under a fresh signing key). Old public keys are retained."""
    if new_key:
        generate_key(conn, env)
    return issue(conn, env, agent_id)


def init(conn: sqlite3.Connection, env: PassportEnv) -> list[dict]:
    """Idempotent: creates a signing key if none, and an active passport for each agent lacking one."""
    if conn.execute("SELECT 1 FROM passport_keys WHERE retired_at IS NULL").fetchone() is None:
        generate_key(conn, env)
    out = []
    for agent_id in AGENTS:
        if conn.execute("SELECT 1 FROM agent_passports WHERE agent_id=? AND status='active'", (agent_id,)).fetchone():
            continue
        out.append(issue(conn, env, agent_id))
    return out
