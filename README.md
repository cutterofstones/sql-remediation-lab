# sql-remediation-lab

[![CI](https://github.com/cutterofstones/sql-remediation-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/cutterofstones/sql-remediation-lab/actions/workflows/ci.yml)

**Why it matters:** practice production firefighting discipline on dirty data: **detect → dry-run → apply → verify**, with exit codes automation can trust.

**Ops-style SQL firefighting lab:** seed a dirty SQLite database, **detect** issues, **dry-run** a plan, **apply** idempotent fixes transactionally, then **verify** the DB is clean.

Sanitised portfolio data only — not from any employer system.

## When you’d use this

| Situation | Command |
|-----------|---------|
| On-call: something’s wrong in the data — what’s broken? | `detect` |
| Show the fix plan before touching rows | `dry-run` |
| Apply safe, repeatable remediations | `apply` |
| Prove the fire is out | `verify` (exit 0) |

Same habit as real platform work: **detect → plan → apply → verify**, with exit codes automation/CI can use.


## Demo output

![detect → dry-run → verify](docs/detect-dryrun.png)

*CI-tested flow: seed intentional bad rows, fail `detect` (exit 1), plan with `dry-run`, `apply`, then `verify` (exit 0).*

## Finding types (seeded)

| Type | Example | Remediation |
|------|---------|-------------|
| `orphan_order` | order points at missing customer | `status=quarantined` |
| `duplicate_email` | two customers share an email | keep lowest id; rewrite others |
| `null_email` | null/blank email | `missing-{id}@invalid.lab` |
| `stuck_job` | job left in `running` | mark `failed` + note |

## Architecture

```
seed (intentional bad rows)
        │
        ▼
   detect findings ──exit 1 if dirty──► dry-run plan
        │                                    │
        └──────────── apply (txn + audit) ◄──┘
                         │
                         ▼
                      verify
```

Audit trail: `remediation_audit` table (mode, finding_type, detail).

## Requirements

- **Python 3.10+** (stdlib only — `sqlite3`)

## Test it (Windows PowerShell)

```powershell
cd $HOME
git clone https://github.com/cutterofstones/sql-remediation-lab.git
cd sql-remediation-lab

python -m unittest discover -s tests -v

python src\cli.py --db data\lab.db seed

python src\cli.py --db data\lab.db detect
echo $LASTEXITCODE

python src\cli.py --db data\lab.db dry-run

python src\cli.py --db data\lab.db apply
echo $LASTEXITCODE

python src\cli.py --db data\lab.db verify
echo $LASTEXITCODE
```

**Expect:**

- Unit tests `OK`
- `detect` / `dry-run` → exit **1** (findings present)
- `apply` then `verify` → exit **0**
- Second `apply` is a no-op (idempotent)

Mac / Linux: use `python3` and `echo $?`.

## What's inside

| Path | Purpose |
|------|---------|
| `src/seed.py` | Schema + dirty lab data |
| `src/remediate.py` | Detect / plan / apply / verify |
| `src/cli.py` | Command-line entrypoint |
| `tests/` | Temp-DB unit + CLI pipeline tests |
| `data/` | Local DB output (gitignored `*.db`) |

## Author

cutterofstones
