"""Operator CLI: python -m backend.passports init | issue <agent> | rotate <agent> [--new-key] | revoke <agent> | list"""
from __future__ import annotations

import argparse
import sys

from ..config import get_settings
from ..db import connect, migrate
from . import AGENTS, PassportEnv
from .issuer import IssuerError, init, issue, revoke, rotate


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m backend.passports", description="FOMO passport bureau (operator only)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="create signing key and issue the four agent passports if missing")
    for name in ("issue", "revoke"):
        sp = sub.add_parser(name)
        sp.add_argument("agent", choices=sorted(AGENTS))
    sp = sub.add_parser("rotate", help="issue a new revision (old revision becomes superseded)")
    sp.add_argument("agent", choices=sorted(AGENTS))
    sp.add_argument("--new-key", action="store_true", help="also rotate the Ed25519 signing key")
    sub.add_parser("list")
    args = p.parse_args(argv)

    s = get_settings()
    problems = [x for x in s.problems() if "PASSPORT_KEY_DIR" in x]
    if problems:
        print("Configuration error: " + "; ".join(problems), file=sys.stderr)
        return 2
    env = PassportEnv.from_settings(s)
    conn = connect(s.db_path)
    migrate(conn)
    try:
        if args.cmd == "init":
            issued = init(conn, env)
            print(f"Issued {len(issued)} passport(s)." if issued else "All four passports already active.")
            for r in issued:
                print(f"  {r['passport_id']} rev {r['revision']} expires {r['expires_at']}")
        elif args.cmd == "issue":
            r = issue(conn, env, args.agent)
            print(f"{r['passport_id']} rev {r['revision']} expires {r['expires_at']}")
        elif args.cmd == "rotate":
            r = rotate(conn, env, args.agent, new_key=args.new_key)
            print(f"{r['passport_id']} rotated to rev {r['revision']} (key {r['kid']})")
        elif args.cmd == "revoke":
            revoke(conn, args.agent)
            print(f"{AGENTS[args.agent]['passport_id']} revoked")
        elif args.cmd == "list":
            for row in conn.execute("SELECT passport_id, revision, status, expires_at, kid FROM agent_passports "
                                    "ORDER BY passport_id, revision"):
                print(f"{row['passport_id']:<14} rev {row['revision']:<3} {row['status']:<10} {row['expires_at']}  {row['kid']}")
    except IssuerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
