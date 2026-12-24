"""Read-only tools exposed to investigation code."""
from __future__ import annotations
import os, re, sqlite3
from pathlib import Path

DEFAULT_ROW_LIMIT = 100
_DB_PATH = None
_FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|pragma|attach|detach|reindex|vacuum|replace|create|truncate)\b", re.I)

def configure_payment_db(path: str) -> None:
    global _DB_PATH; _DB_PATH = path

def query_payment_db(sql: str) -> dict:
    if not isinstance(sql, str) or not sql.strip(): raise ValueError("A SELECT statement is required")
    statement = sql.strip()
    if not re.match(r"^select\b", statement, re.I): raise ValueError("Only SELECT statements are allowed")
    if _FORBIDDEN.search(statement) or "--" in statement or "/*" in statement or "*/" in statement:
        raise ValueError("SQL statement contains a blocked operation or comment")
    if ";" in statement: raise ValueError("Only one SELECT statement is allowed")
    path = _DB_PATH or os.getenv("REWIND_DB", "rewind.db")
    limit = int(os.getenv("REWIND_SQL_ROW_LIMIT", str(DEFAULT_ROW_LIMIT)))
    if limit < 1 or limit > 10_000: limit = DEFAULT_ROW_LIMIT
    try: db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    except sqlite3.Error as exc: raise ValueError("Payment database is unavailable") from exc
    try:
        db.row_factory = sqlite3.Row
        cursor = db.execute(f"SELECT * FROM ({statement}) AS rewind_read_only LIMIT {limit + 1}")
        rows = cursor.fetchmany(limit + 1)
        if len(rows) > limit: raise ValueError(f"Query exceeds the {limit}-row limit")
        return {"columns": [c[0] for c in cursor.description or []], "rows": [list(row) for row in rows]}
    except sqlite3.Error as exc: raise ValueError(f"Read-only query failed: {exc}") from exc
    finally: db.close()
