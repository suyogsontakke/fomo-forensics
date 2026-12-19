"""Isolated scratch workspace (temporary DB + temporary passport keys) for evaluation and benchmark.

Keeps baseline and test outputs away from verified case reports and from the real passport registry."""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from ..db import connect, migrate, tx, utcnow
from ..passports import PassportEnv
from ..passports.issuer import init as init_passports
from . import records, run_service


class Workspace:
    def __init__(self, base: PassportEnv, timeout_s: float = 30.0, options: dict[str, Any] | None = None):
        self.dir = Path(tempfile.mkdtemp(prefix="fomo-ws-"))
        self.db = self.dir / "ws.db"
        self.conn = connect(self.db)
        migrate(self.conn)
        self.penv = PassportEnv(base.issuer, base.audience, base.ttl_days, base.policy_version, self.dir / "keys")
        init_passports(self.conn, self.penv)
        self.timeout_s = timeout_s
        self.options = options or {}
        self.users = {name: self._user(name) for name in ("owner", "other")}

    def _user(self, name: str) -> int:
        with tx(self.conn):
            return self.conn.execute("INSERT INTO users(username, password_hash, created_at) VALUES (?, 'n/a', ?)",
                                     (f"ws-{name}", utcnow())).lastrowid

    def renv(self, **options: Any) -> run_service.RunEnv:
        return run_service.RunEnv(self.db, self.penv, self.timeout_s, dict(self.options, **options))

    def case(self, scenario: str, seed: int, owner: str = "owner") -> sqlite3.Row:
        c = records.create_case(self.conn, self.users[owner], scenario, seed)
        return records.get_case(self.conn, c["case_id"], self.users[owner])

    def refresh(self, case: sqlite3.Row) -> sqlite3.Row:
        return self.conn.execute("SELECT * FROM cases WHERE id=?", (case["id"],)).fetchone()

    def investigate(self, case: sqlite3.Row, wallet: str, start: str, end: str, **options: Any) -> dict[str, Any]:
        case = self.refresh(case)
        r = run_service.start_investigation(self.conn, self.renv(**options), case, wallet, start, end,
                                            case["current_version"])
        run_service.wait(r["run_id"])
        return run_service.run_summary(self.conn, r["run_id"])

    def release(self, case: sqlite3.Row, fixture_id: str, **options: Any) -> dict[str, Any]:
        case = self.refresh(case)
        out = run_service.release_evidence(self.conn, self.renv(**options), case, fixture_id, case["current_version"])
        if out["run_id"] and not out["duplicate"]:
            run_service.wait(out["run_id"])
        return out

    def close(self) -> None:
        try:
            self.conn.close()
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)

    def __enter__(self) -> "Workspace":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()
