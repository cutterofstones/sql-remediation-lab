"""Detect findings and apply idempotent remediations."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finding:
    finding_type: str
    key: str
    detail: str
    remediation: str


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def detect(conn: sqlite3.Connection) -> list[Finding]:
    findings: list[Finding] = []

    for row in conn.execute(
        """
        SELECT o.id, o.customer_id, o.status
        FROM orders o
        LEFT JOIN customers c ON c.id = o.customer_id
        WHERE c.id IS NULL AND o.status != 'quarantined'
        ORDER BY o.id
        """
    ):
        findings.append(
            Finding(
                "orphan_order",
                f"order:{row['id']}",
                f"order {row['id']} references missing customer_id={row['customer_id']}",
                "set status=quarantined",
            )
        )

    for row in conn.execute(
        """
        SELECT email, GROUP_CONCAT(id) AS ids, COUNT(*) AS n
        FROM customers
        WHERE email IS NOT NULL AND TRIM(email) != ''
        GROUP BY lower(email)
        HAVING COUNT(*) > 1
        ORDER BY email
        """
    ):
        findings.append(
            Finding(
                "duplicate_email",
                f"email:{row['email']}",
                f"email {row['email']} used by customer ids {row['ids']}",
                "keep lowest id; rewrite other emails to unique lab placeholders",
            )
        )

    for row in conn.execute(
        """
        SELECT id, name, email FROM customers
        WHERE email IS NULL OR TRIM(email) = ''
        ORDER BY id
        """
    ):
        findings.append(
            Finding(
                "null_email",
                f"customer:{row['id']}",
                f"customer {row['id']} ({row['name']}) has null/blank email",
                "set email=missing-{id}@invalid.lab",
            )
        )

    for row in conn.execute(
        """
        SELECT id, name, updated_at FROM jobs
        WHERE status = 'running'
        ORDER BY id
        """
    ):
        findings.append(
            Finding(
                "stuck_job",
                f"job:{row['id']}",
                f"job {row['id']} ({row['name']}) stuck running since {row['updated_at']}",
                "set status=failed with remediation note",
            )
        )

    return findings


def _audit(
    conn: sqlite3.Connection, mode: str, finding_type: str, detail: str
) -> None:
    conn.execute(
        "INSERT INTO remediation_audit (mode, finding_type, detail) VALUES (?, ?, ?)",
        (mode, finding_type, detail),
    )


def plan_actions(conn: sqlite3.Connection, findings: list[Finding]) -> list[dict]:
    """Expand findings into concrete row-level actions (for dry-run display)."""
    actions: list[dict] = []
    for f in findings:
        if f.finding_type == "orphan_order":
            order_id = int(f.key.split(":")[1])
            actions.append(
                {
                    "type": f.finding_type,
                    "sql": "UPDATE orders SET status='quarantined' WHERE id=? AND status!=?",
                    "params": [order_id, "quarantined"],
                    "detail": f.detail,
                }
            )
        elif f.finding_type == "null_email":
            cust_id = int(f.key.split(":")[1])
            actions.append(
                {
                    "type": f.finding_type,
                    "sql": "UPDATE customers SET email=? WHERE id=?",
                    "params": [f"missing-{cust_id}@invalid.lab", cust_id],
                    "detail": f.detail,
                }
            )
        elif f.finding_type == "stuck_job":
            job_id = int(f.key.split(":")[1])
            actions.append(
                {
                    "type": f.finding_type,
                    "sql": "UPDATE jobs SET status='failed', note=? WHERE id=? AND status='running'",
                    "params": [
                        "auto-remediated: stuck running",
                        job_id,
                    ],
                    "detail": f.detail,
                }
            )
        elif f.finding_type == "duplicate_email":
            email = f.key.split(":", 1)[1]
            ids = [
                r[0]
                for r in conn.execute(
                    "SELECT id FROM customers WHERE lower(email)=lower(?) ORDER BY id",
                    (email,),
                )
            ]
            keep = ids[0]
            for dup_id in ids[1:]:
                actions.append(
                    {
                        "type": f.finding_type,
                        "sql": "UPDATE customers SET email=? WHERE id=?",
                        "params": [f"twin+{dup_id}@invalid.lab", dup_id],
                        "detail": f"keep customer {keep}; rewrite customer {dup_id}",
                    }
                )
    return actions


def apply(conn: sqlite3.Connection, *, dry_run: bool = False) -> dict:
    findings = detect(conn)
    actions = plan_actions(conn, findings)
    mode = "dry-run" if dry_run else "apply"
    before = {k: 0 for k in ("orphan_order", "duplicate_email", "null_email", "stuck_job")}
    for f in findings:
        before[f.finding_type] = before.get(f.finding_type, 0) + 1

    changed = 0
    if not dry_run:
        try:
            for action in actions:
                cur = conn.execute(action["sql"], action["params"])
                if cur.rowcount:
                    changed += cur.rowcount
                    _audit(conn, mode, action["type"], action["detail"])
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    else:
        for action in actions:
            _audit(conn, mode, action["type"], action["detail"])
            changed += 1
        conn.commit()

    after_findings = detect(conn) if not dry_run else findings
    after = {k: 0 for k in before}
    for f in after_findings:
        after[f.finding_type] = after.get(f.finding_type, 0) + 1

    return {
        "mode": mode,
        "findings_before": before,
        "findings_after": after if not dry_run else before,
        "actions_planned": len(actions),
        "rows_changed": changed if not dry_run else 0,
        "actions": actions,
    }


def verify(conn: sqlite3.Connection) -> list[Finding]:
    return detect(conn)


def findings_to_json(findings: list[Finding]) -> str:
    return json.dumps([asdict(f) for f in findings], indent=2)
