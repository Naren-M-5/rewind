import json
import sqlite3

from analytics.run_analytics import load_queries, run_queries


def seed_analytics_db(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE tasks(id TEXT PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL,
            detail TEXT NOT NULL, time TEXT NOT NULL, dedupe TEXT UNIQUE);
        CREATE TABLE operations(key TEXT PRIMARY KEY, task_id TEXT, kind TEXT,
            status TEXT, result TEXT, created TEXT NOT NULL);
    """)
    tasks = [
        ("refund-task", json.dumps({"id": "refund-task", "created": "2025-01-01T00:00:00+00:00", "payment": "refunded", "fulfillment": "failed", "merchant_terminal": True, "artifact": None, "delivery": "pending", "decision": {"action": "refund"}})),
        ("delivery-task", json.dumps({"id": "delivery-task", "created": "2025-01-01T00:00:00+00:00", "payment": "captured", "fulfillment": "completed", "merchant_terminal": True, "artifact": "report", "delivery": "pending", "decision": {"action": "redeliver"}})),
        ("review-task", json.dumps({"id": "review-task", "created": "2025-01-01T00:00:00+00:00", "payment": "pending", "fulfillment": "failed", "merchant_terminal": True, "artifact": None, "delivery": "pending", "decision": {"action": "review"}})),
    ]
    db.executemany("INSERT INTO tasks VALUES (?, ?)", tasks)
    db.executemany("INSERT INTO events(task_id, kind, source, detail, time, dedupe) VALUES (?, ?, ?, ?, ?, ?)", [
        ("refund-task", "TASK_CREATED", "user", "{}", "2025-01-01T00:00:00+00:00", None),
        ("refund-task", "REFUND_COMPLETED", "emulator", "{}", "2025-01-01T01:00:00+00:00", None),
        ("delivery-task", "TASK_CREATED", "user", "{}", "2025-01-01T00:00:00+00:00", None),
        ("review-task", "TASK_CREATED", "user", "{}", "2025-01-01T00:00:00+00:00", None),
    ])
    db.execute("INSERT INTO operations VALUES ('op-1', 'refund-task', 'refund', 'done', '{}', '2025-01-01T00:30:00+00:00')")
    db.commit(); db.close()


def test_all_analytics_queries_run_against_seeded_database(tmp_path):
    path = tmp_path / "analytics.db"
    seed_analytics_db(path)
    results = run_queries(path, load_queries())
    assert set(results) == {"case_outcomes", "operation_retry_detection", "payment_execution_delivery_mismatches", "resolution_times"}
    assert results["case_outcomes"][0]["total_cases"] == 3
    assert results["case_outcomes"][0]["refund"] == 1
    assert results["case_outcomes"][0]["redelivery"] == 1
    assert results["case_outcomes"][0]["human_review"] == 1
    # Every seeded task has at least a TASK_CREATED timestamp, so all three
    # have a measurable recorded event span (zero for the review case).
    assert results["resolution_times"][0]["resolved_cases"] == 3
