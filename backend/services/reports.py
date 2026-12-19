"""Immutable report snapshots: canonical JSON + escaped HTML, hashed and stored once."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..config import APP_NAME, APP_SHORT
from .records import format_amount

_env = Environment(loader=FileSystemLoader(Path(__file__).resolve().parent.parent / "templates"),
                   autoescape=select_autoescape(["html", "j2"]), trim_blocks=True, lstrip_blocks=True)
_env.filters["amount"] = format_amount

HTML_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False)


def build_snapshot(*, case: dict, run: dict, findings: list[dict], trace: dict, passports: list[dict],
                   stamps_summary: dict, mode: str, retry_count: int, generated_at: str,
                   references: list[dict] | None = None) -> dict[str, Any]:
    return {
        "product": APP_NAME, "product_short": APP_SHORT, "report_type": "baseline" if mode == "baseline" else "verified",
        "case": case, "run": run, "generated_at": generated_at,
        "scope": {"wallet": run["wallet"], "start_utc": run["start_utc"], "end_utc": run["end_utc"],
                  "dataset_version": run["dataset_version"]},
        "observed": {"scoped_record_ids": trace.get("scoped_ids", []), "inbound_count": trace.get("inbound_count", 0),
                     "inbound_minor": trace.get("inbound_minor", 0), "outbound_count": trace.get("outbound_count", 0),
                     "outbound_minor": trace.get("outbound_minor", 0), "paths": trace.get("paths", [])[:100],
                     "paths_truncated": trace.get("truncated", False),
                     "ambiguous_ties": trace.get("ambiguous_ties", []), "limits": trace.get("limits", {})},
        "findings": findings,
        "references": references or [],
        "no_review_worthy_pattern": not findings,
        "retry_count": retry_count,
        "passports": passports,
        "gate": stamps_summary,
        "statement": "Findings describe observable records only. They do not establish that the same funds moved, "
                     "common ownership, coordination, guilt or innocence. A human analyst decides the outcome.",
    }


def render_html(snapshot: dict[str, Any]) -> str:
    return _env.get_template("report.html.j2").render(r=snapshot)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
