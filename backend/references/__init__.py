"""Public reference library: general AML/forensics typology guidance fetched once by the operator with Olostep.

Why it exists: FOMO's challenger (Light) must actively look for innocent explanations, and every alternative
says what evidence would distinguish it. A reference grounds that "what would distinguish it" in public guidance,
with its sources pinned by URL, retrieval time and content hash.

Rules (see docs/DECISIONS.md, "Public reference library"):
- Fetching is an operator step (`python -m backend.references fetch --yes`). The web app and the agents never
  call the internet; at runtime they read the local pack only.
- Questions are generic and fixed in this catalog. No case data, wallet ID or amount is ever sent out.
- A reference enters a case only when an analyst releases it, exactly like R05: new dataset version, new run,
  earlier reports untouched.
- A reference describes a pattern in general. It never makes an alternative plausible on its own and says
  nothing about any wallet; Near enforces this.
- Fetched text is untrusted: control characters are stripped, lengths are bounded, and it is only ever shown as text.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .olostep import NOT_FOUND, Olostep

PROVIDER = "olostep"
ANSWER_CREDITS = 20  # documented price of POST /v1/answers
MAX_SOURCES = 4
JSON_FORMAT = {"summary": "", "legitimate_indicators": [""], "distinguishing_records": [""], "limitations": ""}

CATALOG: dict[str, dict[str, Any]] = {
    "P01": {
        "topic": "payment_processing",
        "category": "typology_payment_processing",
        "title": "Legitimate payment processing and merchant settlement",
        "applies_to": ["fan_in", "fan_in_then_outflow"],
        "alternative_prefix": "Routine payment processing",
        "task": ("Using public guidance from financial regulators or AML standard setters (for example FATF, "
                 "FinCEN or the FCA), describe how a legitimate payment processor or merchant typically receives "
                 "many similar customer payments and later makes an aggregated settlement payment, and which "
                 "records distinguish that legitimate activity from structuring or layering. Cite the sources."),
    },
    "P02": {
        "topic": "incomplete_history",
        "category": "typology_incomplete_history",
        "title": "Outflows larger than visible inflows when history is incomplete",
        "applies_to": ["outflow_exceeds_observed_inflow"],
        "alternative_prefix": "Balance held",
        "task": ("Using public guidance on blockchain or transaction-monitoring investigations, explain why an "
                 "account can send more than the inflows visible to an investigator when the transaction history "
                 "is incomplete (for example an opening balance or activity outside the data coverage window), "
                 "and which records an investigator should obtain to resolve it. Cite the sources."),
    },
}

_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁦-⁩]")


def _clean(v: Any, limit: int) -> str | None:
    if not isinstance(v, str):
        return None
    v = " ".join(_CTRL.sub(" ", v).split())
    if not v or v.strip().upper() == NOT_FOUND:
        return None
    return v[:limit]


def _clean_list(v: Any, items: int = 6, limit: int = 300) -> list[str]:
    out = [c for c in (_clean(x, limit) for x in (v if isinstance(v, list) else [])) if c]
    return list(dict.fromkeys(out))[:items]


def _https(url: str) -> bool:
    return bool(re.fullmatch(r"https://[^\s/$.?#][^\s]{1,2000}", url))


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def entry_hash(entry: dict[str, Any]) -> str:
    body = {k: v for k, v in entry.items() if k != "entry_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def build_entry(record_id: str, answer: dict[str, Any], snapshots: list[dict[str, Any]], retrieved_utc: str) -> dict:
    """Turn an Olostep answer (+ source snapshots) into a bounded, hashed pack entry."""
    spec = CATALOG[record_id]
    c = answer["content"]
    fields = {"summary": _clean(c.get("summary"), 1200),
              "legitimate_indicators": _clean_list(c.get("legitimate_indicators")),
              "distinguishing_records": _clean_list(c.get("distinguishing_records")),
              "limitations": _clean(c.get("limitations"), 600)}
    not_found = sorted(k for k in JSON_FORMAT if not fields[k])
    by_url = {s["url"]: s for s in snapshots}
    sources = []
    for url in [u for u in answer["sources"] if _https(u)][:MAX_SOURCES]:
        s = by_url.get(url, {})
        sources.append({"url": url, "title": _clean(s.get("title"), 200), "status_code": s.get("status_code"),
                        "scrape_id": s.get("scrape_id"), "markdown_sha256": s.get("markdown_sha256"),
                        "markdown_chars": s.get("markdown_chars")})
    entry = {"record_id": record_id, "topic": spec["topic"], "category": spec["category"], "title": spec["title"],
             "applies_to": spec["applies_to"], "alternative_prefix": spec["alternative_prefix"], "task": spec["task"],
             "provider": PROVIDER, "endpoint": "POST /v1/answers", "answer_id": answer.get("answer_id"),
             "retrieved_utc": retrieved_utc, **fields, "not_found_fields": not_found, "sources": sources,
             "credits": {"answer": ANSWER_CREDITS,
                         "scrapes": sum(int(s.get("credits_consumed") or 0) for s in snapshots)},
             "releasable": bool(fields["summary"]) and bool(sources)}
    entry["entry_sha256"] = entry_hash(entry)
    return entry


def snapshot(client: Olostep, url: str) -> dict[str, Any]:
    """Pin a source by content hash. Only the hash, length, title and status are stored, never the page text."""
    s = client.scrape_markdown(url)
    md = s["markdown"] or ""
    return {"url": url, "scrape_id": s["scrape_id"], "status_code": s["status_code"], "title": s["title"],
            "markdown_sha256": hashlib.sha256(md.encode("utf-8")).hexdigest() if md else None,
            "markdown_chars": len(md), "credits_consumed": s["credits_consumed"]}


def fetch(client: Olostep, ids: list[str], snapshots: bool = True) -> list[dict[str, Any]]:
    entries = []
    for rid in ids:
        ans = client.answer(CATALOG[rid]["task"], JSON_FORMAT)
        snaps = []
        if snapshots:
            for url in [u for u in ans["sources"] if _https(u)][:MAX_SOURCES]:
                try:
                    snaps.append(snapshot(client, url))
                except Exception as e:  # a source that cannot be pinned stays listed, unpinned
                    snaps.append({"url": url, "error": type(e).__name__})
        entries.append(build_entry(rid, ans, snaps, utcnow()))
    return entries


def write_pack(path: Path, entries: list[dict[str, Any]]) -> None:
    existing = {e["record_id"]: e for e in load_pack(path)[0].values()} if path.exists() else {}
    existing.update({e["record_id"]: e for e in entries})
    pack = {"pack_version": 1, "provider": PROVIDER, "generated_utc": utcnow(),
            "entries": [existing[k] for k in sorted(existing)]}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(pack, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load_pack(path: Path) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Return (valid entries by record_id, problems). Tampered or malformed entries are excluded, not trusted."""
    if not path.exists():
        return {}, []
    try:
        pack = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {}, [f"pack unreadable: {type(e).__name__}"]
    ok: dict[str, dict[str, Any]] = {}
    problems: list[str] = []
    for e in pack.get("entries") or []:
        rid = e.get("record_id") if isinstance(e, dict) else None
        if rid not in CATALOG:
            problems.append(f"{rid}: not in the reference catalog")
        elif e.get("entry_sha256") != entry_hash(e):
            problems.append(f"{rid}: content hash mismatch (edited after fetch)")
        elif e.get("task") != CATALOG[rid]["task"] or not all(_https(s.get("url", "")) for s in e.get("sources", [])):
            problems.append(f"{rid}: does not match the catalog question or has a non-https source")
        else:
            ok[rid] = e
    return ok, problems


def releasable(path: Path) -> dict[str, dict[str, Any]]:
    return {k: v for k, v in load_pack(path)[0].items() if v.get("releasable")}


def to_record(entry: dict[str, Any]) -> dict[str, Any]:
    details = {k: entry[k] for k in ("topic", "title", "applies_to", "alternative_prefix", "task", "provider",
                                     "endpoint", "answer_id", "retrieved_utc", "summary", "legitimate_indicators",
                                     "distinguishing_records", "limitations", "not_found_fields", "sources",
                                     "entry_sha256")}
    return {"record_id": entry["record_id"], "kind": "reference", "wallet_id": None, "category": entry["category"],
            "summary": entry["title"], "source": f"{PROVIDER}:/v1/answers", "observed_utc": entry["retrieved_utc"],
            "received_utc": entry["retrieved_utc"], "details": details}
