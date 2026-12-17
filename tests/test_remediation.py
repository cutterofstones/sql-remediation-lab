#!/usr/bin/env python3
"""End-to-end remediation tests on a temp SQLite DB."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from remediate import apply, connect, detect, verify  # noqa: E402
from seed import seed  # noqa: E402


class RemediationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "lab.db"
        seed(self.db)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_seed_has_expected_finding_types(self) -> None:
        conn = connect(self.db)
        try:
            findings = detect(conn)
        finally:
            conn.close()
        types = {f.finding_type for f in findings}
        self.assertEqual(
            types,
            {"orphan_order", "duplicate_email", "null_email", "stuck_job"},
        )
        self.assertGreaterEqual(len(findings), 6)

    def test_dry_run_does_not_clean_data(self) -> None:
        conn = connect(self.db)
        try:
            before = len(detect(conn))
            apply(conn, dry_run=True)
            after = len(detect(conn))
        finally:
            conn.close()
        self.assertEqual(before, after)

    def test_apply_then_verify_clean(self) -> None:
        conn = connect(self.db)
        try:
            result = apply(conn, dry_run=False)
            self.assertGreater(result["rows_changed"], 0)
            residual = verify(conn)
        finally:
            conn.close()
        self.assertEqual(residual, [])

    def test_apply_is_idempotent(self) -> None:
        conn = connect(self.db)
        try:
            apply(conn, dry_run=False)
            second = apply(conn, dry_run=False)
            self.assertEqual(second["actions_planned"], 0)
            self.assertEqual(second["rows_changed"], 0)
            self.assertEqual(verify(conn), [])
        finally:
            conn.close()

    def test_cli_full_pipeline(self) -> None:
        cli = SRC / "cli.py"
        db = self.db

        def run(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, str(cli), "--db", str(db), *args],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )

        # re-seed via CLI
        self.assertEqual(run("seed").returncode, 0)
        det = run("detect")
        self.assertEqual(det.returncode, 1)
        self.assertIn("orphan_order", det.stdout)
        dry = run("dry-run")
        self.assertEqual(dry.returncode, 1)
        self.assertEqual(run("apply").returncode, 0)
        self.assertEqual(run("verify").returncode, 0)
        # second detect should be clean
        self.assertEqual(run("detect").returncode, 0)


if __name__ == "__main__":
    unittest.main()
