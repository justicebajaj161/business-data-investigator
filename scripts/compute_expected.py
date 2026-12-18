"""Independently recompute expected results from the JSON fixtures.

This is the *answer-key cross-check*. It intentionally:
  * reads only JSON (tasks/data/seed.json + data/extension_rows.json), never the SQLite file,
  * uses plain Python loops, never SQL,
  * imports nothing from the application package,
so a bug in the app's SQL cannot leak into the expected values.

Usage:
  python scripts/compute_expected.py --check   # compare with the hand-verified reference files (exit 1 on mismatch)
  python scripts/compute_expected.py --print   # print computed values (review by hand before updating a reference file)

The reference files are updated by hand, never written by this script.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED_JSON = ROOT / "tasks" / "data" / "seed.json"
EXTENSION_JSON = ROOT / "data" / "extension_rows.json"
SEED_EXPECTED = ROOT / "tasks" / "data" / "expected-seed-results.json"
EXTENDED_EXPECTED = ROOT / "tests" / "reference" / "expected_extended.json"

MONTHS = {
    "2026-07": ("2026-07-01", "2026-08-01"),
    "2026-08": ("2026-08-01", "2026-09-01"),
    "2026-09": ("2026-09-01", "2026-10-01"),
    "2026-10": ("2026-10-01", "2026-11-01"),
}


def load(include_extension: bool) -> dict[str, list[dict]]:
    data = json.loads(SEED_JSON.read_text(encoding="utf-8"))
    if include_extension:
        ext = json.loads(EXTENSION_JSON.read_text(encoding="utf-8"))
        for table in ("customers", "orders", "refunds"):
            data[table] = data[table] + ext[table]
    return data


def in_period(day: str, start: str, end_exclusive: str) -> bool:
    # ISO YYYY-MM-DD strings sort chronologically, so string comparison is exact here.
    return start <= day < end_exclusive


def totals(data: dict, start: str, end: str, segment: str | None = None) -> dict[str, int]:
    seg_of_customer = {c["customer_id"]: c["segment"] for c in data["customers"]}
    order_by_id = {o["order_id"]: o for o in data["orders"]}

    gross = 0
    for o in data["orders"]:  # one pass over orders: each order counted at most once
        if in_period(o["order_date"], start, end) and (segment is None or seg_of_customer[o["customer_id"]] == segment):
            gross += o["amount_cents"]

    refunds = 0
    for r in data["refunds"]:  # separate pass over refunds, segment via the original order's customer
        original_customer = order_by_id[r["order_id"]]["customer_id"]
        if in_period(r["refund_date"], start, end) and (segment is None or seg_of_customer[original_customer] == segment):
            refunds += r["amount_cents"]

    return {"gross_cents": gross, "refunds_cents": refunds, "net_cents": gross - refunds}


def naive_join_gross(data: dict, start: str, end: str) -> int:
    """The WRONG calculation (orders LEFT JOIN refunds, then sum order amounts). Used only to document the trap."""
    total = 0
    for o in data["orders"]:
        if in_period(o["order_date"], start, end):
            matches = sum(1 for r in data["refunds"] if r["order_id"] == o["order_id"])
            total += o["amount_cents"] * max(matches, 1)
    return total


def compute_extended() -> dict:
    data = load(include_extension=True)
    periods = {m: {"start": s, "end_exclusive": e, **totals(data, s, e)} for m, (s, e) in MONTHS.items()}
    aug, sep = periods["2026-08"], periods["2026-09"]
    segments = {
        m: {seg: totals(data, *MONTHS[m], segment=seg) for seg in sorted({c["segment"] for c in data["customers"]})}
        for m in ("2026-08", "2026-09")
    }
    o3_refunds = [r for r in data["refunds"] if r["order_id"] == "O3"]
    sep_s, sep_e = MONTHS["2026-09"]
    order_month = {o["order_id"]: o["order_date"][:7] for o in data["orders"]}
    earlier = [r for r in data["refunds"] if in_period(r["refund_date"], sep_s, sep_e) and order_month[r["order_id"]] < "2026-09"]
    return {
        "row_counts": {t: len(data[t]) for t in ("customers", "orders", "refunds")},
        "periods": periods,
        "aug_to_sep": {
            "gross_change_cents": sep["gross_cents"] - aug["gross_cents"],
            "refunds_change_cents": sep["refunds_cents"] - aug["refunds_cents"],
            "net_change_cents": sep["net_cents"] - aug["net_cents"],
        },
        "segments": segments,
        "multi_refund_order": {
            "order_id": "O3",
            "refund_ids": sorted(r["refund_id"] for r in o3_refunds),
            "refunds_cents": sum(r["amount_cents"] for r in o3_refunds),
            "september_gross_contribution_cents": sum(
                o["amount_cents"] for o in data["orders"] if o["order_id"] == "O3" and in_period(o["order_date"], sep_s, sep_e)
            ),
            "naive_join_september_gross_cents": naive_join_gross(data, sep_s, sep_e),
        },
        "september_refunds_on_earlier_orders": {
            "refund_ids": sorted(r["refund_id"] for r in earlier),
            "refunds_cents": sum(r["amount_cents"] for r in earlier),
        },
    }


def compute_seed() -> dict:
    data = load(include_extension=False)
    aug = totals(data, *MONTHS["2026-08"])
    sep = totals(data, *MONTHS["2026-09"])
    return {
        "periods": [
            {"start": MONTHS["2026-08"][0], "end_exclusive": MONTHS["2026-08"][1], **aug},
            {"start": MONTHS["2026-09"][0], "end_exclusive": MONTHS["2026-09"][1], **sep},
        ],
        "net_change_cents": sep["net_cents"] - aug["net_cents"],
        "september_segments": {seg: totals(data, *MONTHS["2026-09"], segment=seg) for seg in ("small", "large")},
    }


def diff(expected: object, actual: object, path: str = "") -> list[str]:
    """Compare only keys present in `actual` (reference files also carry notes/metadata)."""
    if isinstance(actual, dict):
        if not isinstance(expected, dict):
            return [f"{path}: expected {expected!r}, computed {actual!r}"]
        out: list[str] = []
        for k, v in actual.items():
            if k not in expected:
                out.append(f"{path}.{k}: missing from reference file")
            else:
                out.extend(diff(expected[k], v, f"{path}.{k}"))
        return out
    if isinstance(actual, list) and isinstance(expected, list) and len(actual) == len(expected):
        return [m for i, (e, a) in enumerate(zip(expected, actual)) for m in diff(e, a, f"{path}[{i}]")]
    return [] if expected == actual else [f"{path}: reference {expected!r} != computed {actual!r}"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--print", action="store_true")
    args = parser.parse_args()

    computed = {"seed": compute_seed(), "extended": compute_extended()}
    if args.print:
        print(json.dumps(computed, indent=2))
        return 0

    failures = 0
    for name, ref_path, value in (
        ("seed", SEED_EXPECTED, computed["seed"]),
        ("extended", EXTENDED_EXPECTED, computed["extended"]),
    ):
        problems = diff(json.loads(ref_path.read_text(encoding="utf-8")), value)
        status = "OK" if not problems else "MISMATCH"
        print(f"[{status}] {name}: {ref_path.relative_to(ROOT)}")
        for p in problems:
            print(f"    {p}")
        failures += bool(problems)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
