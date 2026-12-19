"""Deterministic synthetic fixtures (PRD page 3). Fictional wallets, fictional unit TXU.

Scale: 1 TXU = 100 minor units; every amount is an integer of minor units.
Reference date: 2026-03-14 (fictional). All times UTC, ISO-8601 with 'Z'.
Run `python -m backend.fixtures.generator` to rewrite the seed-42 JSON fixtures."""
from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCENARIOS = ("shared_payment_hub", "missing_history", "normal_payments")
UNIT = "TXU"
SCALE = 100
FIXTURE_DIR = Path(__file__).resolve().parent
TS_FMT = "%Y-%m-%dT%H:%M:%SZ"


def _ts(dt: datetime) -> str:
    return dt.strftime(TS_FMT)


def _dt(s: str) -> datetime:
    return datetime.strptime(s, TS_FMT).replace(tzinfo=timezone.utc)


def _tx(tx_id: str, frm: str, to: str, amount_minor: int, when: datetime, source: str) -> dict[str, Any]:
    return {"tx_id": tx_id, "from_wallet": frm, "to_wallet": to, "amount_minor": amount_minor, "unit": UNIT,
            "timestamp_utc": _ts(when), "observed_utc": _ts(when + timedelta(minutes=2)),
            "received_utc": _ts(when + timedelta(minutes=5)), "source": source, "introduced_version": 1}


def _noise(rng: random.Random, wallets: list[str], count: int, start: datetime, days: int,
           first_id: int, prefix: str, source: str, used: set[str]) -> list[dict[str, Any]]:
    out = []
    n = first_id
    while len(out) < count:
        frm, to = rng.sample(wallets, 2)
        when = start + timedelta(seconds=rng.randrange(days * 86400 // 60) * 60)
        if _ts(when) in used:  # keep ties deliberate only
            continue
        used.add(_ts(when))
        amount = rng.randrange(5 * SCALE, 500 * SCALE)
        out.append(_tx(f"{prefix}{n:03d}", frm, to, amount, when, source))
        n += 1
    return out


def _shared_payment_hub(seed: int) -> dict[str, Any]:
    rng = random.Random(f"shared_payment_hub:{seed}")
    day = datetime(2026, 3, 14, tzinfo=timezone.utc)
    src = "Synthetic ledger export A"
    core = [
        _tx("T01", "W-A", "W-H", 100 * SCALE, day.replace(hour=13, minute=0), src),
        _tx("T02", "W-B", "W-H", 101 * SCALE, day.replace(hour=13, minute=5), src),
        _tx("T03", "W-C", "W-H", 99 * SCALE, day.replace(hour=13, minute=9), src),
        _tx("T04", "W-H", "W-Z", 250 * SCALE, day.replace(hour=14, minute=0), src),
        # Later, unrelated amount from W-Z: shows a 3-hop path without implying the same funds moved on.
        _tx("T05", "W-Z", "W-05", 120 * SCALE, day.replace(hour=15, minute=30), src),
    ]
    noise_wallets = [f"W-{i:02d}" for i in range(1, 31)]
    used = {t["timestamp_utc"] for t in core}
    noise = _noise(rng, noise_wallets, rng.randint(150, 190), datetime(2026, 3, 10, tzinfo=timezone.utc), 10,
                   100, "T", src, used)
    # Deliberate parallel transfers (distinct IDs, identical endpoints/amount/time) and a timestamp tie.
    par_t = datetime(2026, 3, 15, 9, 30, tzinfo=timezone.utc)
    tie_t = datetime(2026, 3, 16, 10, 0, tzinfo=timezone.utc)
    special = [
        _tx("T900", "W-07", "W-08", 42 * SCALE, par_t, src),
        _tx("T901", "W-07", "W-08", 42 * SCALE, par_t, src),
        _tx("T902", "W-11", "W-12", 60 * SCALE, tie_t, src),
        _tx("T903", "W-12", "W-13", 55 * SCALE, tie_t, src),
    ]
    wallets = [("W-A", "Sender A"), ("W-B", "Sender B"), ("W-C", "Sender C"), ("W-H", "Hub wallet H"),
               ("W-Z", "Recipient Z")] + [(w, f"Background wallet {w[2:]}") for w in noise_wallets]
    return {
        "brief": "Three similar receipts reach W-H within nine minutes and W-H pays W-Z later the same hour. "
                 "A context record (R05) can be released as new evidence.",
        "wallets": [{"wallet_id": w, "label": label} for w, label in wallets],
        "transactions": core + noise + special,
        "records": [],
        "releasable": [{
            "record_id": "R05", "kind": "context", "wallet_id": "W-H", "category": "payment_processor",
            "summary": "W-H routinely processes customer payments",
            "source": "Synthetic merchant registry extract",
            "observed_utc": "2026-03-14T16:00:00Z", "received_utc": "2026-03-14T16:05:00Z",
            "details": {"activity": "customer payment processing", "registered_since": "2025-11-02"},
        }],
        "suggested_scope": {"wallet": "W-H", "start_utc": "2026-03-14T12:00:00Z", "end_utc": "2026-03-14T18:00:00Z"},
        "annotations": {"parallel_pair": ["T900", "T901"], "tie_pair": ["T902", "T903"]},
    }


def _missing_history(seed: int) -> dict[str, Any]:
    rng = random.Random(f"missing_history:{seed}")
    day = datetime(2026, 3, 14, tzinfo=timezone.utc)
    src = "Synthetic ledger export B (partial archive)"
    core = [
        _tx("M01", "W-D", "W-M", 80 * SCALE, day.replace(hour=13, minute=10), src),
        _tx("M02", "W-E", "W-M", 70 * SCALE, day.replace(hour=13, minute=40), src),
        _tx("M03", "W-M", "W-K", 400 * SCALE, day.replace(hour=15, minute=0), src),
    ]
    noise_wallets = [f"W-{i:02d}" for i in range(1, 26)]
    used = {t["timestamp_utc"] for t in core}
    noise = _noise(rng, noise_wallets, rng.randint(120, 160), datetime(2026, 3, 12, tzinfo=timezone.utc), 6,
                   100, "M", src, used)
    wallets = [("W-D", "Sender D"), ("W-E", "Sender E"), ("W-M", "Wallet M (partial history)"),
               ("W-K", "Recipient K")] + [(w, f"Background wallet {w[2:]}") for w in noise_wallets]
    return {
        "brief": "W-M sends more than the archive shows it receiving. Records before 12 March are missing, "
                 "so the source of the balance cannot be established.",
        "wallets": [{"wallet_id": w, "label": label} for w, label in wallets],
        "transactions": core + noise,
        "records": [{
            "record_id": "G01", "kind": "coverage_gap", "wallet_id": "W-M", "category": "archive_gap",
            "summary": "The source archive has no records for W-M before 2026-03-12 00:00 UTC",
            "source": "Synthetic archive coverage report", "observed_utc": "2026-03-14T00:00:00Z",
            "received_utc": "2026-03-14T00:05:00Z", "details": {"coverage_start": "2026-03-12T00:00:00Z"},
        }],
        "releasable": [],
        "suggested_scope": {"wallet": "W-M", "start_utc": "2026-03-14T00:00:00Z", "end_utc": "2026-03-15T00:00:00Z"},
        "annotations": {},
    }


def _normal_payments(seed: int) -> dict[str, Any]:
    rng = random.Random(f"normal_payments:{seed}")
    src = "Synthetic merchant ledger C"
    customers = [f"W-C{i:02d}" for i in range(1, 41)]
    # Amount ladder spaced >=3% apart, so no near-equal (+/-2%) receipts appear within a day.
    ladder, a = [], 5.0
    while a <= 80:
        ladder.append(int(round(a * SCALE)))
        a *= 1.031
    txs, n = [], 1
    for d in range(7):
        day = datetime(2026, 3, 9 + d, tzinfo=timezone.utc)
        amounts = rng.sample(ladder, rng.randint(16, 24))
        minutes = sorted(rng.sample(range(9 * 60, 20 * 60), len(amounts)))
        day_total = 0
        for amt, minute in zip(amounts, minutes):
            txs.append(_tx(f"N{n:03d}", rng.choice(customers), "W-S", amt, day + timedelta(minutes=minute), src))
            day_total += amt
            n += 1
        payout = day_total - day_total // 50  # 2% processing fee retained
        txs.append(_tx(f"N{n:03d}", "W-S", "W-BANK", payout, day.replace(hour=21), src))
        n += 1
    wallets = [("W-S", "Merchant S"), ("W-BANK", "Settlement account")] + [(c, f"Customer {c[3:]}") for c in customers]
    return {
        "brief": "A merchant wallet receives varied customer payments every day and settles once each evening. "
                 "A valid investigation may find nothing review-worthy.",
        "wallets": [{"wallet_id": w, "label": label} for w, label in wallets],
        "transactions": txs,
        "records": [],
        "releasable": [],
        "suggested_scope": {"wallet": "W-S", "start_utc": "2026-03-13T00:00:00Z", "end_utc": "2026-03-14T00:00:00Z"},
        "annotations": {},
    }


_BUILDERS = {"shared_payment_hub": _shared_payment_hub, "missing_history": _missing_history,
             "normal_payments": _normal_payments}


def generate(scenario: str, seed: int) -> dict[str, Any]:
    if scenario not in _BUILDERS:
        raise ValueError(f"unknown scenario {scenario!r}")
    body = _BUILDERS[scenario](seed)
    body["transactions"].sort(key=lambda t: (t["timestamp_utc"], t["tx_id"]))
    fixture = {"scenario": scenario, "seed": seed, "unit": UNIT, "scale": SCALE,
               "reference_date": "2026-03-14", **body}
    validate(fixture)
    return fixture


def canonical(fixture: dict[str, Any]) -> str:
    return json.dumps(fixture, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def fixture_sha256(fixture: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(fixture).encode("utf-8")).hexdigest()


class FixtureError(ValueError):
    pass


def validate(fixture: dict[str, Any]) -> None:
    """Reject malformed and duplicate records. Parallel transfers (distinct IDs) are allowed."""
    wallets = {w["wallet_id"] for w in fixture["wallets"]}
    if len(wallets) != len(fixture["wallets"]):
        raise FixtureError("duplicate wallet id")
    seen: set[str] = set()
    n = len(fixture["transactions"])
    if not 100 <= n <= 300:
        raise FixtureError(f"scenario must have 100-300 transfers, got {n}")
    for t in fixture["transactions"]:
        validate_transaction(t, wallets)
        if t["tx_id"] in seen:
            raise FixtureError(f"duplicate record id {t['tx_id']}")
        seen.add(t["tx_id"])
    for r in fixture["records"] + fixture["releasable"]:
        if r["record_id"] in seen:
            raise FixtureError(f"duplicate record id {r['record_id']}")
        if r["wallet_id"] not in wallets:
            raise FixtureError(f"{r['record_id']}: unknown wallet")
        seen.add(r["record_id"])


def validate_transaction(t: dict[str, Any], wallets: set[str]) -> None:
    required = ("tx_id", "from_wallet", "to_wallet", "amount_minor", "unit", "timestamp_utc", "observed_utc",
                "received_utc", "source", "introduced_version")
    for k in required:
        if k not in t:
            raise FixtureError(f"{t.get('tx_id', '?')}: missing {k}")
    if not isinstance(t["amount_minor"], int) or isinstance(t["amount_minor"], bool) or t["amount_minor"] <= 0:
        raise FixtureError(f"{t['tx_id']}: amount_minor must be a positive integer")
    if t["from_wallet"] == t["to_wallet"]:
        raise FixtureError(f"{t['tx_id']}: self-transfer")
    if t["from_wallet"] not in wallets or t["to_wallet"] not in wallets:
        raise FixtureError(f"{t['tx_id']}: unknown wallet")
    if t["unit"] != UNIT:
        raise FixtureError(f"{t['tx_id']}: unit must be {UNIT}")
    for k in ("timestamp_utc", "observed_utc", "received_utc"):
        try:
            _dt(t[k])
        except (ValueError, TypeError):
            raise FixtureError(f"{t['tx_id']}: {k} must be UTC ISO-8601 like 2026-03-14T13:00:00Z")


def write_seed_fixtures(seed: int = 42) -> list[Path]:
    paths = []
    for s in SCENARIOS:
        p = FIXTURE_DIR / f"{s}.json"
        p.write_text(canonical(generate(s, seed)), encoding="utf-8", newline="\n")
        paths.append(p)
    return paths


if __name__ == "__main__":
    for p in write_seed_fixtures():
        print(p.name)
