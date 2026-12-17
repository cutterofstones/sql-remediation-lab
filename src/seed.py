"""Create schema and seed sanitised lab data (including intentional bad rows)."""

from __future__ import annotations

import sqlite3
from pathlib import Path


SCHEMA = """
PRAGMA foreign_keys = OFF;

DROP TABLE IF EXISTS remediation_audit;
DROP TABLE IF EXISTS jobs;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  email TEXT
);

CREATE TABLE orders (
  id INTEGER PRIMARY KEY,
  customer_id INTEGER NOT NULL,
  status TEXT NOT NULL,
  amount_cents INTEGER NOT NULL
);

CREATE TABLE jobs (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  status TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  note TEXT
);

CREATE TABLE remediation_audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL DEFAULT (datetime('now')),
  mode TEXT NOT NULL,
  finding_type TEXT NOT NULL,
  detail TEXT NOT NULL
);
"""


def seed(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA)
        # Good customers
        conn.executemany(
            "INSERT INTO customers (id, name, email) VALUES (?, ?, ?)",
            [
                (1, "Ada Lovelace", "ada@lab.example"),
                (2, "Grace Hopper", "grace@lab.example"),
                (3, "Duplicate One", "twin@lab.example"),
                (4, "Duplicate Two", "twin@lab.example"),  # duplicate email
                (5, "No Email", None),  # null email
                (6, "Blank Email", ""),  # blank email
            ],
        )
        # Orders: two orphans (customer 999 / 42 missing)
        conn.executemany(
            "INSERT INTO orders (id, customer_id, status, amount_cents) VALUES (?, ?, ?, ?)",
            [
                (101, 1, "paid", 2500),
                (102, 2, "paid", 4000),
                (103, 999, "paid", 1500),  # orphan
                (104, 42, "pending", 900),  # orphan
            ],
        )
        # Jobs: one healthy, two stuck running
        conn.executemany(
            "INSERT INTO jobs (id, name, status, updated_at, note) VALUES (?, ?, ?, ?, ?)",
            [
                (1, "nightly-backup", "success", "2026-12-17T01:00:00Z", None),
                (2, "invoice-batch", "running", "2026-12-10T08:00:00Z", None),
                (3, "sync-users", "running", "2026-12-01T12:00:00Z", None),
            ],
        )
        conn.commit()
    finally:
        conn.close()
