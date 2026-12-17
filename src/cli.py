#!/usr/bin/env python3
"""CLI: seed | detect | dry-run | apply | verify."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from remediate import apply, connect, detect, findings_to_json, verify  # noqa: E402
from seed import seed  # noqa: E402

DEFAULT_DB = Path("data/lab.db")


def _print_counts(title: str, findings) -> None:
    counts: dict[str, int] = {}
    for f in findings:
        counts[f.finding_type] = counts.get(f.finding_type, 0) + 1
    print(title)
    if not counts:
        print("  (none)")
        return
    for k in sorted(counts):
        print(f"  {k}: {counts[k]}")


def cmd_seed(db: Path) -> int:
    seed(db)
    print(f"Seeded lab database: {db}")
    return 0


def cmd_detect(db: Path) -> int:
    if not db.is_file():
        print(f"ERROR: database not found: {db}", file=sys.stderr)
        return 2
    conn = connect(db)
    try:
        findings = detect(conn)
    finally:
        conn.close()
    _print_counts("=== Detect findings ===", findings)
    print(findings_to_json(findings))
    return 1 if findings else 0


def cmd_dry_run(db: Path) -> int:
    if not db.is_file():
        print(f"ERROR: database not found: {db}", file=sys.stderr)
        return 2
    conn = connect(db)
    try:
        result = apply(conn, dry_run=True)
    finally:
        conn.close()
    print("=== Dry-run plan ===")
    print(json.dumps({k: result[k] for k in result if k != "actions"}, indent=2))
    print(f"actions_planned: {result['actions_planned']}")
    for a in result["actions"]:
        print(f"  - {a['type']}: {a['detail']}")
    return 1 if result["actions_planned"] else 0


def cmd_apply(db: Path) -> int:
    if not db.is_file():
        print(f"ERROR: database not found: {db}", file=sys.stderr)
        return 2
    conn = connect(db)
    try:
        before = detect(conn)
        result = apply(conn, dry_run=False)
        after = detect(conn)
    finally:
        conn.close()
    print("=== Apply ===")
    print(json.dumps({k: result[k] for k in result if k != "actions"}, indent=2))
    _print_counts("findings before:", before)
    _print_counts("findings after:", after)
    return 0 if not after else 1


def cmd_verify(db: Path) -> int:
    if not db.is_file():
        print(f"ERROR: database not found: {db}", file=sys.stderr)
        return 2
    conn = connect(db)
    try:
        findings = verify(conn)
    finally:
        conn.close()
    _print_counts("=== Verify ===", findings)
    if findings:
        print(findings_to_json(findings))
        print("VERIFY FAIL: residual findings")
        return 1
    print("VERIFY OK: no residual findings")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="SQL remediation lab: seed / detect / dry-run / apply / verify"
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB,
        help=f"SQLite path (default: {DEFAULT_DB})",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed", help="Create/replace lab DB with intentional bad data")
    sub.add_parser("detect", help="List findings (exit 1 if any)")
    sub.add_parser("dry-run", help="Show remediation plan without changing rows")
    sub.add_parser("apply", help="Apply remediations transactionally")
    sub.add_parser("verify", help="Confirm DB is clean (exit 1 if findings remain)")

    args = parser.parse_args(argv)
    db: Path = args.db

    commands = {
        "seed": cmd_seed,
        "detect": cmd_detect,
        "dry-run": cmd_dry_run,
        "apply": cmd_apply,
        "verify": cmd_verify,
    }
    return commands[args.command](db)


if __name__ == "__main__":
    raise SystemExit(main())
