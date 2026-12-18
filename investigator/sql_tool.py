"""Read-only SQL tool used by the LLM (and by the app's own verification queries).

Four independent layers. Any one of them alone blocks a write:
  1. Statement check: exactly one statement, and it must start with SELECT or WITH.
  2. sqlite3 authorizer: allows only SELECT/READ (+ functions, recursive CTEs) on the three business tables.
     Writes, DDL, PRAGMA, ATTACH, transactions and reads of sqlite_master are denied while SQLite prepares the statement.
  3. Database-level read-only: the file is opened with URI `mode=ro`, and `PRAGMA query_only = ON` is set.
  4. Resource limits: a wall-clock timeout (progress handler) and a result-row cap.

Every call returns a `QueryOutcome`, a result or a clear structured error, and never raises for bad SQL.
"""

from __future__ import annotations

import hashlib
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from investigator.domain import ALLOWED_TABLES

MAX_SQL_CHARS = 5000
_SQLITE_RECURSIVE = getattr(sqlite3, "SQLITE_RECURSIVE", 33)

# Authorizer action codes (https://sqlite.org/c3ref/c_alter_table.html). Listed explicitly because the sqlite3
# module also exposes unrelated integer constants (e.g. SQLITE_LIMIT_*) that collide with these values.
_ACTION_NAMES = dict(enumerate(
    "CREATE_INDEX CREATE_TABLE CREATE_TEMP_INDEX CREATE_TEMP_TABLE CREATE_TEMP_TRIGGER CREATE_TEMP_VIEW "
    "CREATE_TRIGGER CREATE_VIEW DELETE DROP_INDEX DROP_TABLE DROP_TEMP_INDEX DROP_TEMP_TABLE DROP_TEMP_TRIGGER "
    "DROP_TEMP_VIEW DROP_TRIGGER DROP_VIEW INSERT PRAGMA READ SELECT TRANSACTION UPDATE ATTACH DETACH ALTER_TABLE "
    "REINDEX ANALYZE CREATE_VTABLE DROP_VTABLE FUNCTION SAVEPOINT RECURSIVE".split(),
    start=1,
))
_ALWAYS_DENIED_PREFIXES = ("sqlite_", "pragma_")


@dataclass
class QueryOutcome:
    """Result of one query attempt. `ok=False` carries error_type: rejected | sql_error | timeout."""

    ok: bool
    sql: str
    columns: list[str] = field(default_factory=list)
    rows: list[list[Any]] = field(default_factory=list)
    row_count: int = 0
    truncated: bool = False
    error_type: str | None = None
    error: str | None = None
    warnings: list[str] = field(default_factory=list)
    elapsed_ms: int = 0

    def for_model(self) -> dict[str, Any]:
        """The deterministic view sent back to the LLM (no timings, so replayed conversations match exactly)."""
        if not self.ok:
            return {"ok": False, "error_type": self.error_type, "error": self.error}
        out: dict[str, Any] = {
            "ok": True,
            "columns": self.columns,
            "rows": self.rows,
            "row_count": self.row_count,
            "truncated": self.truncated,
        }
        if self.warnings:
            out["warnings"] = self.warnings
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "columns": self.columns,
            "rows": self.rows,
            "row_count": self.row_count,
            "truncated": self.truncated,
            "error_type": self.error_type,
            "error": self.error,
            "warnings": self.warnings,
            "elapsed_ms": self.elapsed_ms,
        }


# ---------------------------------------------------------------------------------------------------------------------
# Layer 1: statement check
# ---------------------------------------------------------------------------------------------------------------------

def _scan(sql: str) -> tuple[str, int]:
    """Return (sql with comments and literals blanked out, number of statement-separating semicolons).

    A trailing semicolon (followed only by whitespace) is not counted as a separator.
    """
    out: list[str] = []
    i, n = 0, len(sql)
    separators = 0
    while i < n:
        ch = sql[i]
        if ch == "-" and sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j == -1 else j
            out.append(" ")
            continue
        if ch == "/" and sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            i = n if j == -1 else j + 2
            out.append(" ")
            continue
        if ch in ("'", '"', "`", "["):
            close = "]" if ch == "[" else ch
            j = i + 1
            while j < n:
                if sql[j] == close:
                    if close != "]" and j + 1 < n and sql[j + 1] == close:  # escaped quote ('' or "")
                        j += 2
                        continue
                    break
                j += 1
            out.append(" x ")
            i = j + 1
            continue
        if ch == ";":
            if sql[i + 1:].strip():
                separators += 1
            out.append(" ")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out), separators


def check_statement(sql: str) -> str | None:
    """Layer 1. Return an error message if the statement is not a single read-only query, else None."""
    if not isinstance(sql, str) or not sql.strip():
        return "Empty query. Send one SELECT statement."
    if len(sql) > MAX_SQL_CHARS:
        return f"Query is too long ({len(sql)} characters; limit {MAX_SQL_CHARS})."
    cleaned, separators = _scan(sql)
    words = cleaned.split()
    if not words:
        return "Query contains only comments. Send one SELECT statement."
    first = words[0].upper().lstrip("(")
    if first not in ("SELECT", "WITH"):
        return f"Only read-only SELECT queries are allowed; this statement starts with {words[0].upper()!r}."
    if separators:
        return "Only one statement per query is allowed (found ';' followed by another statement)."
    return None


# ---------------------------------------------------------------------------------------------------------------------
# Layer 2: authorizer
# ---------------------------------------------------------------------------------------------------------------------

class _Authorizer:
    """sqlite3 authorizer callback: read access to the three business tables only.

    SQLite also reports a READ for CTE names (e.g. recursive CTEs). Those are query-local aliases, so they are
    allowed. Every real object in the database file that is not a business table is denied, as are SQLite
    internals (sqlite_*) and PRAGMA table-valued functions (pragma_*).
    """

    def __init__(self, real_objects: frozenset[str]) -> None:
        self.real_objects = real_objects
        self.denied: list[str] = []

    def __call__(self, action: int, arg1: str | None, arg2: str | None, db_name: str | None, source: str | None) -> int:
        if action in (sqlite3.SQLITE_SELECT, _SQLITE_RECURSIVE, sqlite3.SQLITE_FUNCTION):
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            name = (arg1 or "").lower()
            if name in ALLOWED_TABLES:
                return sqlite3.SQLITE_OK
            if name in self.real_objects or name.startswith(_ALWAYS_DENIED_PREFIXES):
                self.denied.append(f"reading {arg1!r}")
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK  # CTE alias defined inside this query
        self.denied.append(f"operation {_ACTION_NAMES.get(action, str(action))}" + (f" on {arg1!r}" if arg1 else ""))
        return sqlite3.SQLITE_DENY


# ---------------------------------------------------------------------------------------------------------------------
# The tool
# ---------------------------------------------------------------------------------------------------------------------

def open_readonly(db_path: Path) -> sqlite3.Connection:
    """Layer 3. Open the SQLite file read-only at the database level (URI mode=ro + PRAGMA query_only)."""
    if not db_path.is_file():
        raise FileNotFoundError(f"database file not found: {db_path}")
    con = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, isolation_level=None)
    con.execute("PRAGMA query_only = ON")
    return con


class ReadOnlySQLTool:
    """Runs one query per call against a fresh read-only connection, through all four guard layers."""

    def __init__(self, db_path: Path, *, timeout_s: float = 2.0, max_rows: int = 200) -> None:
        self.db_path = Path(db_path)
        self.timeout_s = timeout_s
        self.max_rows = max_rows
        if not self.db_path.is_file():
            raise FileNotFoundError(f"database file not found: {self.db_path}")
        self._real_objects = _real_object_names(self.db_path)

    def run(self, sql: str) -> QueryOutcome:
        started = time.monotonic()

        problem = check_statement(sql)  # layer 1
        if problem:
            return QueryOutcome(ok=False, sql=sql, error_type="rejected", error=problem)

        con = open_readonly(self.db_path)  # layer 3
        authorizer = _Authorizer(self._real_objects)
        con.set_authorizer(authorizer)  # layer 2 (installed after the PRAGMA, which it would deny)
        deadline = started + self.timeout_s
        con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 1000)  # layer 4: timeout
        try:
            cur = con.execute(sql)
            columns = [d[0] for d in (cur.description or [])]
            fetched = cur.fetchmany(self.max_rows + 1)  # layer 4: row cap
        except sqlite3.Error as exc:
            return self._error(sql, exc, authorizer, started)
        finally:
            con.close()

        truncated = len(fetched) > self.max_rows
        rows = [[_jsonable(v) for v in row] for row in fetched[: self.max_rows]]
        warnings: list[str] = []
        if truncated:
            warnings.append(f"Result truncated to the first {self.max_rows} rows. Aggregate in SQL instead of listing rows.")
        if any(isinstance(v, float) for row in rows for v in row):
            warnings.append("Result contains non-integer numbers. Money must stay in integer cents (no division/AVG on money).")
        return QueryOutcome(
            ok=True,
            sql=sql,
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=truncated,
            warnings=warnings,
            elapsed_ms=int((time.monotonic() - started) * 1000),
        )

    def _error(self, sql: str, exc: sqlite3.Error, authorizer: _Authorizer, started: float) -> QueryOutcome:
        elapsed = int((time.monotonic() - started) * 1000)
        message = str(exc)
        if authorizer.denied or "not authorized" in message or "prohibited" in message:
            detail = "; ".join(dict.fromkeys(authorizer.denied)) or message
            return QueryOutcome(
                ok=False, sql=sql, error_type="rejected", elapsed_ms=elapsed,
                error=f"Not allowed: {detail}. Only SELECT on tables {', '.join(ALLOWED_TABLES)} is permitted.",
            )
        if "interrupted" in message:
            return QueryOutcome(
                ok=False, sql=sql, error_type="timeout", elapsed_ms=elapsed,
                error=f"Query exceeded the {self.timeout_s:g}s time limit and was stopped.",
            )
        if "readonly" in message or "read-only" in message:
            return QueryOutcome(ok=False, sql=sql, error_type="rejected", elapsed_ms=elapsed,
                                error=f"Database is read-only: {message}")
        return QueryOutcome(ok=False, sql=sql, error_type="sql_error", elapsed_ms=elapsed, error=f"SQL error: {message}")


def _jsonable(value: Any) -> Any:
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    return value


# ---------------------------------------------------------------------------------------------------------------------
# Helpers for the prompt, reports and tests (app-internal, not exposed to the model)
# ---------------------------------------------------------------------------------------------------------------------

def _real_object_names(db_path: Path) -> frozenset[str]:
    """Names of every table/view/index/trigger in the file (used by the authorizer to tell CTE aliases apart)."""
    con = open_readonly(db_path)
    try:
        names = {r[0].lower() for r in con.execute("SELECT name FROM sqlite_master")}
    finally:
        con.close()
    return frozenset(names | {"sqlite_master", "sqlite_schema", "sqlite_temp_master", "sqlite_temp_schema"})


def read_schema(db_path: Path) -> str:
    """CREATE statements of the allowed tables, read from the DB itself so the prompt always matches the data."""
    con = open_readonly(db_path)
    try:
        rows = con.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).fetchall()
    finally:
        con.close()
    return "\n".join(f"{sql};" for name, sql in rows if name in ALLOWED_TABLES)


def database_checksum(db_path: Path) -> str:
    """sha256 of the database file bytes (used to prove the file is unchanged after a write attempt)."""
    return hashlib.sha256(Path(db_path).read_bytes()).hexdigest()


def row_counts(db_path: Path) -> dict[str, int]:
    con = open_readonly(db_path)
    try:
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ALLOWED_TABLES}
    finally:
        con.close()
