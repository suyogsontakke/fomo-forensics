"""Operator CLI for the public reference library.

  python -m backend.references plan                  questions that would be sent, and the credit estimate (offline)
  python -m backend.references fetch --yes [--only P01] [--no-snapshots]
                                                     call Olostep (spends credits), write the local pack
  python -m backend.references show                  list pack entries and whether each is intact (offline)

The key is read from OLOSTEP_API_KEY in .env and is never printed or written to the pack.
"""
from __future__ import annotations

import argparse
import sys

from ..config import get_settings
from . import ANSWER_CREDITS, CATALOG, MAX_SOURCES, fetch, load_pack, write_pack
from .olostep import Olostep, OlostepError


def _plan(ids: list[str], snapshots: bool) -> None:
    for rid in ids:
        print(f"{rid}  {CATALOG[rid]['title']}\n     asks: {CATALOG[rid]['task']}\n")
    extra = (f" + up to {MAX_SOURCES} source snapshot(s) each via POST /v1/scrapes (per-scrape price is not "
             f"documented; the credits_consumed Olostep reports is recorded in the pack)") if snapshots else ""
    print(f"Estimated cost: {len(ids)} x {ANSWER_CREDITS} credits (POST /v1/answers){extra}.")
    print("No case data, wallet ID or amount is sent; the questions above are fixed in the catalog.")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m backend.references", description="FOMO public reference library (operator only)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "fetch"):
        sp = sub.add_parser(name)
        sp.add_argument("--only", choices=sorted(CATALOG), action="append")
        sp.add_argument("--no-snapshots", action="store_true", help="skip pinning each source with a scrape")
        if name == "fetch":
            sp.add_argument("--yes", action="store_true", help="confirm that Olostep credits will be spent")
    sub.add_parser("show")
    args = p.parse_args(argv)
    s = get_settings()
    path = s.reference_pack

    if args.cmd == "show":
        entries, problems = load_pack(path)
        if not entries and not problems:
            print(f"No reference pack at {path}. Run: python -m backend.references plan")
            return 0
        for rid, e in sorted(entries.items()):
            state = "releasable" if e.get("releasable") else "not releasable (no summary or no source)"
            print(f"{rid}  {e['title']}  [{state}]  retrieved {e['retrieved_utc']}  sources {len(e['sources'])}"
                  f"  missing: {', '.join(e['not_found_fields']) or 'none'}")
        for prob in problems:
            print(f"REJECTED  {prob}")
        return 1 if problems else 0

    ids = args.only or sorted(CATALOG)
    snapshots = not args.no_snapshots
    if args.cmd == "plan" or not args.yes:
        _plan(ids, snapshots)
        if args.cmd == "fetch":
            print("\nNothing was sent. Re-run with --yes to fetch.")
            return 1
        return 0

    key = s.OLOSTEP_API_KEY.get_secret_value()
    try:
        with Olostep(key, s.OLOSTEP_BASE_URL) as client:
            entries = fetch(client, ids, snapshots=snapshots)
    except OlostepError as e:
        print(f"Fetch failed: {e}", file=sys.stderr)
        return 2
    write_pack(path, entries)
    for e in entries:
        used = e["credits"]["answer"] + e["credits"]["scrapes"]
        print(f"{e['record_id']}  {'releasable' if e['releasable'] else 'NOT releasable'}  "
              f"{len(e['sources'])} source(s)  missing: {', '.join(e['not_found_fields']) or 'none'}  credits ~{used}")
    print(f"Pack written to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
