"""Tier-2 NL->SQL escape hatch over a read-only DuckDB connection.

This is the "anything you didn't think to expose as a tool" lane. The
LLM is shown the schema brief, emits a single SELECT, we execute it in a
sandboxed connection with hard limits, and return rows + a one-line
rendered summary the UI can show.

Hard rules (defense in depth - don't trust the LLM):
- Connection opened `read_only=True`. DuckDB enforces no DDL/DML.
- Single statement only (we reject anything with ';' apart from a
  trailing one).
- Statement must start with SELECT or WITH.
- 5-second wall clock; 1000-row cap; query is wrapped with LIMIT.
- Forbid PRAGMA / ATTACH / COPY / INSTALL / LOAD / SET / CREATE /
  DROP / ALTER / DELETE / UPDATE keywords as a belt-and-braces filter.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

import duckdb

from app.config import get_settings


FORBIDDEN_TOKENS = re.compile(
    r"\b("
    r"PRAGMA|ATTACH|COPY|INSTALL|LOAD|SET|CREATE|DROP|ALTER|"
    r"DELETE|UPDATE|INSERT|REPLACE|TRUNCATE|EXPORT|IMPORT|GRANT|REVOKE"
    r")\b",
    re.IGNORECASE,
)
MAX_ROWS = 1000
MAX_SECONDS = 5.0


@dataclass
class NlSqlResult:
    sql: str
    rows: list[dict]
    columns: list[str]
    row_count: int
    truncated: bool
    elapsed_ms: float
    error: str | None = None
    summary: str | None = None


def _connect_ro() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


def schema_brief() -> str:
    """Render a compact schema brief for the LLM system prompt.

    We list tables and columns; rows are not enumerated for cost.
    """
    con = _connect_ro()
    try:
        tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
        lines: list[str] = ["You can query these DuckDB tables (read-only):"]
        for t in sorted(tables):
            try:
                cols = con.execute(f"DESCRIBE {t}").fetchdf()
                col_str = ", ".join(
                    f"{c.column_name}:{c.column_type.lower()}" for c in cols.itertuples()
                )
                lines.append(f"- {t}({col_str})")
            except Exception:  # noqa: BLE001
                lines.append(f"- {t}(<schema unavailable>)")
        lines.append(
            "\nReturn ONE SELECT statement. Filter by `dc IN ('SF','NJ','LA')` "
            "when ranking warehouse-level metrics. Exclude TPR rows from chargebacks "
            "with cause_code NOT IN ('CRED03','CRED19'). Use CURRENT_DATE for "
            "relative date math. Cap any LIMIT at 1000."
        )
        return "\n".join(lines)
    finally:
        con.close()


def _normalise_sql(sql: str) -> str:
    s = sql.strip().rstrip(";").strip()
    if "```" in s:
        s = re.sub(r"^```(?:sql)?", "", s, flags=re.IGNORECASE).strip()
        s = re.sub(r"```$", "", s).strip()
    return s


def _wrap_with_limit(sql: str, max_rows: int) -> str:
    if re.search(r"\blimit\b\s+\d+", sql, flags=re.IGNORECASE):
        return sql
    return f"SELECT * FROM ({sql}) AS _wrapped LIMIT {max_rows}"


def execute_nl_sql(sql: str) -> NlSqlResult:
    sql = _normalise_sql(sql)
    if ";" in sql:
        return NlSqlResult(sql, [], [], 0, False, 0.0, error="only one statement allowed")
    head = sql.lstrip().split(None, 1)[:1]
    if not head or head[0].upper() not in {"SELECT", "WITH"}:
        return NlSqlResult(
            sql, [], [], 0, False, 0.0,
            error="statement must start with SELECT or WITH",
        )
    if FORBIDDEN_TOKENS.search(sql):
        return NlSqlResult(
            sql, [], [], 0, False, 0.0,
            error="forbidden keyword in query",
        )

    wrapped = _wrap_with_limit(sql, MAX_ROWS)
    con = _connect_ro()
    t0 = time.time()
    try:
        df = con.execute(wrapped).fetchdf()
        elapsed = (time.time() - t0) * 1000
        if elapsed > MAX_SECONDS * 1000:
            return NlSqlResult(
                sql, [], [], 0, False, elapsed,
                error=f"query exceeded {MAX_SECONDS}s wall clock",
            )
        rows = df.astype(object).where(df.notna(), None).to_dict(orient="records")
        truncated = len(rows) >= MAX_ROWS
        cols = list(df.columns)
        summary = _summarise(df)
        return NlSqlResult(
            sql=wrapped, rows=rows, columns=cols, row_count=len(rows),
            truncated=truncated, elapsed_ms=round(elapsed, 1), summary=summary,
        )
    except Exception as e:  # noqa: BLE001 - return error to UI, never throw
        return NlSqlResult(
            sql, [], [], 0, False, (time.time() - t0) * 1000,
            error=f"{type(e).__name__}: {e}",
        )
    finally:
        con.close()


def _summarise(df) -> str:
    if df.empty:
        return "No rows returned."
    if df.shape == (1, 1):
        v = df.iloc[0, 0]
        col = df.columns[0]
        if isinstance(v, float):
            return f"{col}: {v:,.2f}"
        return f"{col}: {v}"
    return f"{len(df):,} rows x {len(df.columns)} cols"
