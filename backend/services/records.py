"""Evidence store. Every read is filtered by dataset version (introduced_version <= version)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from ..db import tx, utcnow
from ..errors import AppError, not_found
from .. import references as refs
from ..fixtures.generator import SCALE, UNIT, fixture_sha256, generate

TX_COLS = ("tx_id, from_wallet, to_wallet, amount_minor, unit, timestamp_utc, observed_utc, received_utc, "
           "source, introduced_version")


def format_amount(minor: int) -> str:
    whole, frac = divmod(minor, SCALE)
    return f"{whole} {UNIT}" if frac == 0 else f"{whole}.{frac:02d} {UNIT}"


def create_case(conn: sqlite3.Connection, owner_id: int, scenario: str, seed: int) -> dict[str, Any]:
    fixture = generate(scenario, seed)
    with tx(conn):
        cur = conn.execute("INSERT INTO cases(owner_id, scenario, seed, current_version, fixture_sha256, created_at) "
                           "VALUES (?,?,?,1,?,?)", (owner_id, scenario, seed, fixture_sha256(fixture), utcnow()))
        case_id = cur.lastrowid
        conn.executemany("INSERT INTO wallets(case_id, wallet_id, label) VALUES (?,?,?)",
                         [(case_id, w["wallet_id"], w["label"]) for w in fixture["wallets"]])
        conn.executemany(
            f"INSERT INTO transactions(case_id, {TX_COLS}) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(case_id, t["tx_id"], t["from_wallet"], t["to_wallet"], t["amount_minor"], t["unit"], t["timestamp_utc"],
              t["observed_utc"], t["received_utc"], t["source"], t["introduced_version"])
             for t in fixture["transactions"]])
        for r in fixture["records"]:
            _insert_record(conn, case_id, r, 1)
    return {"case_id": case_id, "dataset_version": 1}


def _insert_record(conn: sqlite3.Connection, case_id: int, r: dict[str, Any], version: int) -> None:
    conn.execute("INSERT INTO records(case_id, record_id, kind, wallet_id, category, summary, source, observed_utc, "
                 "received_utc, details_json, introduced_version) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 (case_id, r["record_id"], r["kind"], r["wallet_id"], r["category"], r["summary"], r["source"],
                  r["observed_utc"], r["received_utc"], json.dumps(r.get("details", {}), sort_keys=True), version))


def release_fixture(conn: sqlite3.Connection, case_id: int, fixture_id: str, new_version: int,
                    reference_pack: Path | None = None) -> None:
    """Insert a releasable synthetic record, or a public reference from the local pack, at new_version.
    Caller holds the transaction."""
    if fixture_id in refs.CATALOG:
        entry = refs.releasable(reference_pack).get(fixture_id) if reference_pack else None
        if entry is None:
            raise AppError(422, "REFERENCE_NOT_AVAILABLE",
                           f"{fixture_id} is not in the local reference library (operator: python -m backend.references)")
        _insert_record(conn, case_id, refs.to_record(entry), new_version)
        return
    case = conn.execute("SELECT scenario, seed FROM cases WHERE id=?", (case_id,)).fetchone()
    fixture = generate(case["scenario"], case["seed"])
    match = [r for r in fixture["releasable"] if r["record_id"] == fixture_id]
    if not match:
        raise AppError(422, "FIXTURE_NOT_RELEASABLE", f"{fixture_id} is not a releasable fixture for this scenario")
    _insert_record(conn, case_id, match[0], new_version)


def get_case(conn: sqlite3.Connection, case_id: int, owner_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM cases WHERE id=? AND owner_id=?", (case_id, owner_id)).fetchone()
    if row is None:
        raise not_found("Case")
    return row


def check_version(case: sqlite3.Row, version: int | None) -> int:
    v = case["current_version"] if version is None else version
    if v < 1 or v > case["current_version"]:
        raise AppError(404, "VERSION_NOT_FOUND", f"Dataset version {v} does not exist",
                       {"current_version": case["current_version"]})
    return v


def tx_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["record_type"] = "transfer"
    d["record_id"] = d["tx_id"]
    d["amount_display"] = format_amount(d["amount_minor"])
    return d


def rec_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["details"] = json.loads(d.pop("details_json"))
    d["record_type"] = d["kind"]
    return d


def transfers(conn: sqlite3.Connection, case_id: int, version: int, wallet: str | None = None,
              start_utc: str | None = None, end_utc: str | None = None) -> list[dict[str, Any]]:
    sql = f"SELECT {TX_COLS} FROM transactions WHERE case_id=? AND introduced_version<=?"
    args: list[Any] = [case_id, version]
    if wallet:
        sql += " AND (from_wallet=? OR to_wallet=?)"
        args += [wallet, wallet]
    if start_utc:
        sql += " AND timestamp_utc>=?"
        args.append(start_utc)
    if end_utc:
        sql += " AND timestamp_utc<=?"
        args.append(end_utc)
    sql += " ORDER BY timestamp_utc, tx_id"
    return [tx_dict(r) for r in conn.execute(sql, args)]


def context_records(conn: sqlite3.Connection, case_id: int, version: int, wallet: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM records WHERE case_id=? AND introduced_version<=?"
    args: list[Any] = [case_id, version]
    if wallet:
        sql += " AND wallet_id=?"
        args.append(wallet)
    return [rec_dict(r) for r in conn.execute(sql + " ORDER BY record_id", args)]


def reference_records(conn: sqlite3.Connection, case_id: int, version: int) -> list[dict[str, Any]]:
    return [rec_dict(r) for r in conn.execute("SELECT * FROM records WHERE case_id=? AND introduced_version<=? "
                                              "AND kind='reference' ORDER BY record_id", (case_id, version))]


def lookup(conn: sqlite3.Connection, case_id: int, version: int, ids: Iterable[str]) -> tuple[list[dict], list[str]]:
    """Version visibility is enforced before lookup: unreleased IDs are reported as missing."""
    wanted = list(dict.fromkeys(ids))
    found: dict[str, dict] = {}
    if wanted:
        marks = ",".join("?" * len(wanted))
        for r in conn.execute(f"SELECT {TX_COLS} FROM transactions WHERE case_id=? AND introduced_version<=? "
                              f"AND tx_id IN ({marks})", [case_id, version, *wanted]):
            found[r["tx_id"]] = tx_dict(r)
        for r in conn.execute(f"SELECT * FROM records WHERE case_id=? AND introduced_version<=? "
                              f"AND record_id IN ({marks})", [case_id, version, *wanted]):
            found[r["record_id"]] = rec_dict(r)
    return [found[i] for i in wanted if i in found], [i for i in wanted if i not in found]


def wallets(conn: sqlite3.Connection, case_id: int) -> dict[str, str]:
    return {r["wallet_id"]: r["label"] for r in conn.execute("SELECT wallet_id, label FROM wallets WHERE case_id=?", (case_id,))}
