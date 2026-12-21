"""App-side data checks: key relationships, amount units and dates, run before every investigation.

The brief asks the app to "validate key relationships and amount units". `scripts/build_db.py` validates the committed
DB at build time; these checks validate whatever DB the app is actually pointed at (DB_PATH / --db). Each check is a
fixed SELECT run through the guarded ReadOnlySQLTool, so it is read-only by construction. A check passes when its
query returns no offending rows. Failures become warnings and limitations on the investigation; the model's prompt is
not changed.
"""

from __future__ import annotations

from typing import Any

from investigator.sql_tool import ReadOnlySQLTool

MAX_EXAMPLES = 5

# (name, SQL returning the offending rows). Each SQL selects identifying columns first, for readable examples.
CHECKS: list[tuple[str, str]] = [
    ("Every order references an existing customer",
     "SELECT o.order_id, o.customer_id FROM orders o "
     "LEFT JOIN customers c ON c.customer_id = o.customer_id WHERE c.customer_id IS NULL ORDER BY o.order_id"),
    ("Every refund references an existing order",
     "SELECT r.refund_id, r.order_id FROM refunds r "
     "LEFT JOIN orders o ON o.order_id = r.order_id WHERE o.order_id IS NULL ORDER BY r.refund_id"),
    ("Order amounts are non-negative integer cents",
     "SELECT order_id, amount_cents, typeof(amount_cents) AS stored_type FROM orders "
     "WHERE typeof(amount_cents) <> 'integer' OR amount_cents < 0 ORDER BY order_id"),
    ("Refund amounts are non-negative integer cents",
     "SELECT refund_id, amount_cents, typeof(amount_cents) AS stored_type FROM refunds "
     "WHERE typeof(amount_cents) <> 'integer' OR amount_cents < 0 ORDER BY refund_id"),
    ("Order dates are valid YYYY-MM-DD dates",
     "SELECT order_id, order_date FROM orders WHERE order_date IS NULL OR date(order_date) IS NOT order_date "
     "ORDER BY order_id"),
    ("Refund dates are valid YYYY-MM-DD dates",
     "SELECT refund_id, refund_date FROM refunds WHERE refund_date IS NULL OR date(refund_date) IS NOT refund_date "
     "ORDER BY refund_id"),
    ("Total refunds per order do not exceed the order amount",
     "WITH r AS (SELECT order_id, SUM(amount_cents) AS refunded_cents FROM refunds GROUP BY order_id) "
     "SELECT o.order_id, o.amount_cents, r.refunded_cents FROM r JOIN orders o ON o.order_id = r.order_id "
     "WHERE r.refunded_cents > o.amount_cents ORDER BY o.order_id"),
    ("Every customer has a segment",
     "SELECT customer_id, segment FROM customers WHERE segment IS NULL OR trim(segment) = '' ORDER BY customer_id"),
]


def run_data_checks(tool: ReadOnlySQLTool) -> dict[str, Any]:
    """Run every check; return {ok, passed, total, checks: [{name, ok, count, columns, examples, sql, error}]}."""
    results: list[dict[str, Any]] = []
    for name, sql in CHECKS:
        outcome = tool.run(sql)
        if outcome.ok:
            results.append({"name": name, "ok": outcome.row_count == 0, "count": outcome.row_count,
                            "columns": outcome.columns, "examples": outcome.rows[:MAX_EXAMPLES], "sql": sql,
                            "error": None})
        else:  # e.g. a DB with a different schema: the check could not run, which is itself a failure
            results.append({"name": name, "ok": False, "count": None, "columns": [], "examples": [], "sql": sql,
                            "error": f"{outcome.error_type}: {outcome.error}"})
    passed = sum(r["ok"] for r in results)
    return {"ok": passed == len(results), "passed": passed, "total": len(results), "checks": results}


def failure_messages(summary: dict[str, Any]) -> list[str]:
    """One readable line per failed check, used as investigation warnings."""
    lines = []
    for c in summary["checks"]:
        if c["ok"]:
            continue
        if c["error"]:
            lines.append(f"Data check could not run: {c['name']} ({c['error']}).")
        else:
            shown = "; ".join(", ".join(f"{col}={val}" for col, val in zip(c["columns"], row)) for row in c["examples"])
            lines.append(f"Data check failed: {c['name']}: {c['count']} row(s), e.g. {shown}.")
    return lines
