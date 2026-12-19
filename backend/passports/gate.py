"""Runtime passport gate: the only path from an agent to its tools (PRD page 3).

Sequence per call: trusted context -> signature, algorithm, issuer/audience -> expiry, current registry
revision, active status, policy -> role and capability -> case/run/version binding -> execute bounded
tool -> append stamp. Denials are stamped and raised BEFORE the tool runs. The gate writes stamps
itself, independently of any agent capability."""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from ..db import tx, utcnow
from . import AGENTS, PassportEnv
from .registry import SignatureError, eligibility, verify_signature


class PassportDenied(Exception):
    def __init__(self, agent_id: str, capability: str, tool: str, reason_code: str):
        super().__init__(f"{agent_id} denied {capability} for {tool}: {reason_code}")
        self.agent_id, self.capability, self.tool, self.reason_code = agent_id, capability, tool, reason_code


class RunTimeout(Exception):
    pass


@dataclass
class GateStats:
    checks: int = 0
    denials: int = 0
    gate_ms: float = 0.0


@dataclass
class GateContext:
    conn: sqlite3.Connection
    env: PassportEnv
    run_id: str
    case_id: int
    dataset_version: int
    timeout_s: float
    emit: Callable[..., None]
    started: float = field(default_factory=time.monotonic)
    stats: GateStats = field(default_factory=GateStats)
    _stamp_seq: int = 0

    def next_stamp_seq(self) -> int:
        self._stamp_seq += 1
        return self._stamp_seq


class Gate:
    def __init__(self, ctx: GateContext):
        self.ctx = ctx

    def _pinned(self, agent_id: str) -> tuple[str, int, str] | None:
        row = self.ctx.conn.execute("SELECT passport_id, revision, jws FROM run_passports WHERE run_id=? AND agent_id=?",
                                    (self.ctx.run_id, agent_id)).fetchone()
        return (row["passport_id"], row["revision"], row["jws"]) if row else None

    def _check(self, agent_id: str, capability: str, case_id: int, dataset_version: int) -> tuple[str, int, str]:
        ctx = self.ctx
        if time.monotonic() - ctx.started > ctx.timeout_s:
            return "", 0, "TIMEOUT"
        pinned = self._pinned(agent_id)
        if pinned is None:
            return "", 0, "NO_PINNED_PASSPORT"
        passport_id, revision, token = pinned
        try:
            claims = verify_signature(ctx.conn, ctx.env, token)
        except SignatureError as e:
            return passport_id, revision, e.reason_code
        authorized, _, reason = eligibility(ctx.conn, ctx.env, claims)  # rechecks revocation on every call
        if not authorized:
            return passport_id, revision, reason
        if claims["sub"] != agent_id or claims["passport_id"] != AGENTS[agent_id]["passport_id"]:
            return passport_id, revision, "IDENTITY_MISMATCH"
        if capability not in claims["capabilities"] or capability not in AGENTS[agent_id]["capabilities"]:
            return passport_id, revision, "CAPABILITY_NOT_GRANTED"
        run = ctx.conn.execute("SELECT case_id, dataset_version, status FROM runs WHERE id=?", (ctx.run_id,)).fetchone()
        if run is None or run["case_id"] != case_id or case_id != ctx.case_id:
            return passport_id, revision, "CROSS_CASE"
        if run["dataset_version"] != dataset_version or dataset_version != ctx.dataset_version:
            return passport_id, revision, "VERSION_MISMATCH"
        if run["status"] != "running":
            return passport_id, revision, "RUN_NOT_ACTIVE"
        return passport_id, revision, "ALLOWED"

    def call(self, agent_id: str, capability: str, tool: str, fn: Callable[[], Any], *, case_id: int | None = None,
             dataset_version: int | None = None, record_ids: Callable[[Any], list[str]] | None = None) -> Any:
        ctx = self.ctx
        t0 = time.perf_counter()
        case_id = ctx.case_id if case_id is None else case_id
        dataset_version = ctx.dataset_version if dataset_version is None else dataset_version
        passport_id, revision, reason = self._check(agent_id, capability, case_id, dataset_version)
        check_ms = (time.perf_counter() - t0) * 1000
        ctx.stats.checks += 1
        ctx.stats.gate_ms += check_ms
        if reason != "ALLOWED":
            ctx.stats.denials += 1
            self._stamp(agent_id, passport_id, revision, capability, tool, "deny", reason, [], check_ms)
            ctx.emit("tool.denied", agent=agent_id, tool=tool, decision="deny", outcome=reason,
                     rationale=f"{capability} denied before execution")
            if reason == "TIMEOUT":
                raise RunTimeout(f"run exceeded {ctx.timeout_s}s")
            raise PassportDenied(agent_id, capability, tool, reason)
        result = fn()
        ids = record_ids(result) if record_ids else []
        self._stamp(agent_id, passport_id, revision, capability, tool, "allow", "ALLOWED", ids, check_ms)
        ctx.emit("tool.allowed", agent=agent_id, tool=tool, decision="allow", record_ids=ids,
                 outcome="executed", rationale=capability)
        return result

    def _stamp(self, agent_id: str, passport_id: str, revision: int, capability: str, tool: str, decision: str,
               reason: str, ids: list[str], ms: float) -> None:
        ctx = self.ctx
        with tx(ctx.conn):
            ctx.conn.execute(
                "INSERT INTO passport_stamps(run_id, case_id, seq, agent_id, passport_id, revision, capability, tool, "
                "decision, reason_code, record_ids_json, duration_ms, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ctx.run_id, ctx.case_id, ctx.next_stamp_seq(), agent_id, passport_id or "-", revision, capability,
                 tool, decision, reason, json.dumps(ids[:200]), round(ms, 3), utcnow()))
