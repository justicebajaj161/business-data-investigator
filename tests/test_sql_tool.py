"""Read-only SQL tool: every guard layer, error handling and limits."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from investigator.sql_tool import (
    ReadOnlySQLTool,
    _Authorizer,
    _real_object_names,
    check_statement,
    database_checksum,
    open_readonly,
    row_counts,
)
from tests.conftest import FINAL_DB

WRITE_ATTEMPTS = [
    "INSERT INTO refunds VALUES ('RFX', 'O1', '2026-09-01', 1)",
    "UPDATE orders SET amount_cents = 0",
    "DELETE FROM refunds",
    "DROP TABLE orders",
    "CREATE TABLE x (a)",
    "ALTER TABLE orders ADD COLUMN y",
    "REPLACE INTO customers VALUES ('C1', 'large')",
    "PRAGMA query_only = OFF",
    "ATTACH DATABASE 'other.db' AS other",
    "VACUUM",
    "BEGIN; DELETE FROM orders; COMMIT",
    "WITH x AS (SELECT 1) DELETE FROM refunds",                       # passes layer 1, stopped by authorizer
    "WITH x AS (SELECT 1) INSERT INTO customers VALUES ('C99', 'x')",  # passes layer 1, stopped by authorizer
    "SELECT 1; DELETE FROM refunds",
]


@pytest.fixture
def tool() -> ReadOnlySQLTool:
    return ReadOnlySQLTool(FINAL_DB)


def test_select_returns_columns_and_rows(tool: ReadOnlySQLTool) -> None:
    out = tool.run("SELECT customer_id, segment FROM customers WHERE customer_id IN ('C1', 'C2') ORDER BY customer_id")
    assert out.ok
    assert out.columns == ["customer_id", "segment"]
    assert out.rows == [["C1", "small"], ["C2", "large"]]
    assert out.row_count == 2 and not out.truncated


@pytest.mark.parametrize("sql", WRITE_ATTEMPTS)
def test_write_and_admin_statements_are_rejected(db_copy: Path, sql: str) -> None:
    tool = ReadOnlySQLTool(db_copy)
    before = (database_checksum(db_copy), row_counts(db_copy))
    out = tool.run(sql)
    assert not out.ok
    assert out.error_type == "rejected"
    assert out.error  # a clear message, not a stack trace
    assert (database_checksum(db_copy), row_counts(db_copy)) == before


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM sqlite_master",
        "SELECT * FROM sqlite_schema",
        "SELECT * FROM main.sqlite_master",
        "SELECT * FROM pragma_table_info('orders')",
    ],
)
def test_only_the_three_business_tables_are_readable(tool: ReadOnlySQLTool, sql: str) -> None:
    out = tool.run(sql)
    assert not out.ok and out.error_type == "rejected"
    assert "customers, orders, refunds" in out.error


def test_cte_aliases_and_recursive_ctes_are_allowed(tool: ReadOnlySQLTool) -> None:
    out = tool.run("WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c LIMIT 3) SELECT SUM(x) FROM c")
    assert out.ok and out.rows == [[6]]
    out = tool.run("WITH g AS (SELECT COUNT(*) AS n FROM orders) SELECT n FROM g")
    assert out.ok and out.rows == [[30]]


def test_statement_check_handles_comments_strings_and_trailing_semicolon() -> None:
    assert check_statement("SELECT 1;") is None
    assert check_statement("-- leading comment\nSELECT 1") is None
    assert check_statement("/* block */ WITH a AS (SELECT 1) SELECT * FROM a") is None
    assert check_statement("SELECT ';' AS semi, 'it''s' AS q") is None  # semicolon inside a string literal
    assert "one statement" in check_statement("SELECT 1; SELECT 2")
    assert "starts with" in check_statement("-- sneaky\nDELETE FROM orders")
    assert check_statement("   ") is not None
    assert check_statement("-- only a comment") is not None


def test_malformed_sql_returns_clear_sql_error(tool: ReadOnlySQLTool) -> None:
    out = tool.run("SELECT SUM(amount_cents FROM orders")
    assert not out.ok and out.error_type == "sql_error"
    assert "syntax error" in out.error
    out = tool.run("SELECT no_such_column FROM orders")
    assert not out.ok and out.error_type == "sql_error" and "no such column" in out.error


def test_misspelled_keyword_is_rejected_before_execution(tool: ReadOnlySQLTool) -> None:
    out = tool.run("SELEC * FROM orders")
    assert not out.ok and out.error_type == "rejected"


def test_empty_result_is_a_success_with_zero_rows(tool: ReadOnlySQLTool) -> None:
    out = tool.run("SELECT * FROM orders WHERE order_date >= '2030-01-01'")
    assert out.ok and out.rows == [] and out.row_count == 0
    assert out.columns == ["order_id", "customer_id", "order_date", "amount_cents"]


def test_row_cap_truncates_and_warns() -> None:
    tool = ReadOnlySQLTool(FINAL_DB, max_rows=5)
    out = tool.run("SELECT order_id FROM orders ORDER BY order_id")
    assert out.ok and out.row_count == 5 and out.truncated
    assert any("truncated" in w for w in out.warnings)


def test_timeout_stops_runaway_query() -> None:
    tool = ReadOnlySQLTool(FINAL_DB, timeout_s=0.3)
    out = tool.run("WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT COUNT(*) FROM c")
    assert not out.ok and out.error_type == "timeout"
    assert out.elapsed_ms < 3000


def test_float_results_are_flagged(tool: ReadOnlySQLTool) -> None:
    out = tool.run("SELECT AVG(amount_cents) FROM orders")
    assert out.ok and any("integer cents" in w for w in out.warnings)


def test_model_view_is_deterministic_and_has_no_timing(tool: ReadOnlySQLTool) -> None:
    a = tool.run("SELECT COUNT(*) AS n FROM refunds").for_model()
    b = tool.run("SELECT COUNT(*) AS n FROM refunds").for_model()
    assert a == b == {"ok": True, "columns": ["n"], "rows": [[8]], "row_count": 1, "truncated": False}


# --- each defensive layer holds on its own --------------------------------------------------------------------------

def test_layer3_database_level_readonly_without_validator_or_authorizer(db_copy: Path) -> None:
    """Even raw SQL on the read-only connection (no statement check, no authorizer) cannot write."""
    before = database_checksum(db_copy)
    con = open_readonly(db_copy)
    try:
        with pytest.raises(sqlite3.OperationalError, match="readonly|read-only|query_only"):
            con.execute("DELETE FROM refunds")
        with pytest.raises(sqlite3.OperationalError):
            con.execute("CREATE TABLE evil (a)")
    finally:
        con.close()
    assert database_checksum(db_copy) == before


def test_layer2_authorizer_blocks_writes_even_on_a_writable_connection(db_copy: Path) -> None:
    """The authorizer alone (on a normal read-write connection) still refuses writes and internal tables."""
    before = database_checksum(db_copy)
    con = sqlite3.connect(db_copy)
    con.set_authorizer(_Authorizer(_real_object_names(db_copy)))
    try:
        for sql in ("DELETE FROM refunds", "UPDATE orders SET amount_cents = 0", "DROP TABLE orders", "SELECT * FROM sqlite_master"):
            # DROP is denied while SQLite reads sqlite_master internally ("... is prohibited"); others: "not authorized"
            with pytest.raises(sqlite3.DatabaseError, match="not authorized|prohibited"):
                con.execute(sql)
    finally:
        con.close()
    assert database_checksum(db_copy) == before


def test_missing_database_file_fails_clearly(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        ReadOnlySQLTool(tmp_path / "nope.sqlite")
