"""Build the final extended database from the supplied seed.

Generation method (deterministic, no randomness):
  1. Copy the supplied seed DB  tasks/data/seed.sqlite  ->  data/seed.sqlite
  2. Check the copied seed rows still equal tasks/data/seed.json (nothing drifted).
  3. Insert the hand-designed rows from data/extension_rows.json.
  4. Validate: foreign keys, ISO dates, integer cents, refunds per order <= order amount.
  5. Print row counts and a content hash so a reviewer can confirm they built the same data.

Usage:  python scripts/build_db.py [--out data/seed.sqlite]

This script deliberately imports nothing from the application package.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUPPLIED_SEED_DB = ROOT / "tasks" / "data" / "seed.sqlite"
SUPPLIED_SEED_JSON = ROOT / "tasks" / "data" / "seed.json"
EXTENSION_JSON = ROOT / "data" / "extension_rows.json"
DEFAULT_OUT = ROOT / "data" / "seed.sqlite"

TABLES = {
    "customers": ("customer_id", "segment"),
    "orders": ("order_id", "customer_id", "order_date", "amount_cents"),
    "refunds": ("refund_id", "order_id", "refund_date", "amount_cents"),
}


def fetch_rows(con: sqlite3.Connection, table: str) -> list[dict]:
    cols = TABLES[table]
    cur = con.execute(f"SELECT {', '.join(cols)} FROM {table} ORDER BY {cols[0]}")
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def content_hash(con: sqlite3.Connection) -> str:
    """sha256 over the canonical JSON of every row (stable across SQLite file layouts)."""
    payload = {t: fetch_rows(con, t) for t in TABLES}
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def is_iso_date(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        return dt.date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def validate(con: sqlite3.Connection) -> list[str]:
    """Return a list of problems (empty list = valid)."""
    problems: list[str] = []

    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    if fk:
        problems.append(f"foreign key violations: {fk}")

    for table, date_col in (("orders", "order_date"), ("refunds", "refund_date")):
        for row in fetch_rows(con, table):
            if not is_iso_date(row[date_col]):
                problems.append(f"{table} {row[TABLES[table][0]]}: bad date {row[date_col]!r}")

    for table in ("orders", "refunds"):
        bad = con.execute(
            f"SELECT {TABLES[table][0]}, typeof(amount_cents) FROM {table} "
            "WHERE typeof(amount_cents) <> 'integer' OR amount_cents < 0"
        ).fetchall()
        if bad:
            problems.append(f"{table}: non-integer or negative amounts {bad}")

    # domain.md: "Keep ... total refunds per order at or below its amount."
    over = con.execute(
        """
        SELECT o.order_id, o.amount_cents, r.refunded
        FROM orders o
        JOIN (SELECT order_id, SUM(amount_cents) AS refunded FROM refunds GROUP BY order_id) r
          ON r.order_id = o.order_id
        WHERE r.refunded > o.amount_cents
        """
    ).fetchall()
    if over:
        problems.append(f"refunds exceed order amount: {over}")

    return problems


def observations(con: sqlite3.Connection) -> list[str]:
    """Facts worth knowing about the data that are NOT domain rules (reported, not enforced)."""
    notes: list[str] = []
    early = con.execute(
        "SELECT r.refund_id FROM refunds r JOIN orders o USING(order_id) WHERE r.refund_date < o.order_date"
    ).fetchall()
    notes.append(
        "refund_date >= order_date for every refund"
        if not early
        else f"refunds dated before their order: {[r[0] for r in early]}"
    )
    multi = con.execute(
        "SELECT order_id, COUNT(*) FROM refunds GROUP BY order_id HAVING COUNT(*) > 1"
    ).fetchall()
    notes.append(f"orders with multiple refunds: {multi}")
    span = con.execute(
        "SELECT MIN(d), MAX(d) FROM (SELECT order_date d FROM orders UNION ALL SELECT refund_date FROM refunds)"
    ).fetchone()
    notes.append(f"date coverage (orders + refunds): {span[0]} .. {span[1]}")
    return notes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    out: Path = args.out.resolve()

    # 1. copy supplied seed
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    shutil.copyfile(SUPPLIED_SEED_DB, out)

    con = sqlite3.connect(out)
    con.execute("PRAGMA foreign_keys = ON")

    # 2. the copied seed must equal seed.json exactly
    seed = json.loads(SUPPLIED_SEED_JSON.read_text(encoding="utf-8"))
    for table, cols in TABLES.items():
        expected = sorted((tuple(r[c] for c in cols) for r in seed[table]))
        actual = sorted(tuple(r[c] for c in cols) for r in fetch_rows(con, table))
        if expected != actual:
            print(f"ERROR: supplied seed.sqlite and seed.json disagree on {table}", file=sys.stderr)
            return 1

    # 3. insert extension rows
    ext = json.loads(EXTENSION_JSON.read_text(encoding="utf-8"))
    with con:
        for table, cols in TABLES.items():
            placeholders = ", ".join("?" for _ in cols)
            con.executemany(
                f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})",
                [tuple(r[c] for c in cols) for r in ext[table]],
            )

    # 4. validate
    problems = validate(con)
    if problems:
        for p in problems:
            print(f"INVALID: {p}", file=sys.stderr)
        con.close()
        return 1

    con.execute("VACUUM")

    # 5. report
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    print(f"built {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out.name}")
    print(f"row counts: {counts}")
    print(f"content sha256: {content_hash(con)}")
    for note in observations(con):
        print(f"note: {note}")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
