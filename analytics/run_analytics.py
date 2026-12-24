"""Run the named SQL analytics blocks and export a JSON summary."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from rewind.store import Store


HERE = Path(__file__).resolve().parent
QUERIES_FILE = HERE / "queries.sql"


def load_queries(path: Path = QUERIES_FILE) -> dict[str, str]:
    queries: dict[str, list[str]] = {}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("-- QUERY:"):
            current = line.split(":", 1)[1].strip()
            if not current:
                raise ValueError("Analytics query name cannot be empty")
            queries[current] = []
        elif current is not None:
            queries[current].append(line)
    if not queries:
        raise ValueError(f"No named queries found in {path}")
    return {name: "\n".join(lines).strip().rstrip(";").strip()
            for name, lines in queries.items()}


def run_queries(db_path: str | Path, queries: dict[str, str] | None = None) -> dict[str, list[dict]]:
    """Execute every named query and return JSON-compatible row dictionaries."""
    db_path = Path(db_path)
    if not db_path.exists() or db_path.stat().st_size == 0:
        # Store is REWIND's single schema owner. Opening it here creates the
        # same four tables used by the application, without inventing a second
        # analytics-only schema.
        Store(str(db_path)).db.close()
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    try:
        results = {}
        for name, sql in (queries or load_queries()).items():
            try:
                cursor = connection.execute(sql)
            except sqlite3.OperationalError as exc:
                if "no such table" in str(exc).lower():
                    raise RuntimeError(
                        f"{db_path} is not an initialized REWIND database. "
                        "Start REWIND once or pass the path configured by REWIND_DB. "
                        "An empty database is initialized automatically."
                    ) from exc
                raise
            results[name] = [dict(row) for row in cursor.fetchall()]
        return results
    finally:
        connection.close()


def _format_table(name: str, rows: list[dict]) -> str:
    if not rows:
        return f"{name}\n(no rows)"
    columns = list(rows[0])
    values = [["" if row.get(column) is None else str(row.get(column)) for column in columns]
              for row in rows]
    widths = [max(len(column), *(len(row[index]) for row in values)) for index, column in enumerate(columns)]
    header = " | ".join(column.ljust(widths[index]) for index, column in enumerate(columns))
    divider = "-+-".join("-" * width for width in widths)
    body = [" | ".join(row[index].ljust(widths[index]) for index in range(len(columns))) for row in values]
    return "\n".join([name, header, divider, *body])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Analyze REWIND SQLite recovery records")
    parser.add_argument("--db", default=None, help="Path to the REWIND SQLite database (defaults to REWIND_DB or rewind.db)")
    parser.add_argument("--output", default=str(HERE / "summary.json"), help="Summary JSON output path")
    args = parser.parse_args(argv)
    db_path = args.db or __import__("os").environ.get("REWIND_DB", "rewind.db")
    summary = run_queries(db_path)
    for name, rows in summary.items():
        print(_format_table(name, rows))
        print()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Summary JSON: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
