import asyncio
import json
import sqlite3

import httpx
import pytest

from agent.investigator import Investigator, InvestigatorError
from rag.policy_store import reset_policy_index, search_policy_docs
from rewind.tools import configure_payment_db, query_payment_db


def test_payment_db_allows_select_and_returns_bounded_rows(tmp_path, monkeypatch):
    path = tmp_path / "payments.db"
    db = sqlite3.connect(path)
    db.execute("create table payments(id integer, status text)")
    db.executemany("insert into payments values (?, ?)", [(1, "captured"), (2, "pending")])
    db.commit(); db.close()
    configure_payment_db(str(path))
    assert query_payment_db("SELECT id, status FROM payments ORDER BY id") == {
        "columns": ["id", "status"], "rows": [[1, "captured"], [2, "pending"]]}
    monkeypatch.setenv("REWIND_SQL_ROW_LIMIT", "1")
    with pytest.raises(ValueError, match="row limit"):
        query_payment_db("SELECT * FROM payments")


@pytest.mark.parametrize("sql", [
    "INSERT INTO payments VALUES (3, 'captured')",
    "SELECT * FROM payments; DELETE FROM payments",
    "SELECT * FROM payments WHERE 1=1 -- DROP TABLE payments",
    "PRAGMA journal_mode",
    "SELECT * FROM payments WHERE x = (SELECT 1);",
])
def test_payment_db_rejects_writes_comments_and_multiple_statements(sql, tmp_path):
    configure_payment_db(str(tmp_path / "missing.db"))
    with pytest.raises(ValueError):
        query_payment_db(sql)


def test_policy_rag_retrieves_relevant_sources():
    reset_policy_index()
    results = search_policy_docs("PayPal timeout pending operation stable request ID", top_k=3)
    assert results and all(set(("source", "snippet", "score")) <= set(item) for item in results)
    assert any(item["source"] == "timeout_and_pending_policy.md" for item in results)


def test_investigator_rejects_invalid_schema():
    with pytest.raises(InvestigatorError):
        Investigator.validate_decision('{"kind":"final","tool":"none","recommendation":"refund"}')


def test_investigator_uses_tools_then_returns_valid_result(monkeypatch):
    responses = [
        {"kind": "tool", "tool": "search_policy_docs", "argument": "refund timeout", "recommendation": "human_review"},
        {"kind": "tool", "tool": "payment_state", "argument": "", "recommendation": "human_review"},
        {"kind": "final", "tool": "none", "argument": "", "recommendation": "human_review",
         "reasoning": "Payment state is unresolved.", "evidence_sources": ["payment_state"],
         "policy_citations": ["timeout_and_pending_policy.md"]},
    ]
    investigator = Investigator(policy_search=lambda query, top_k=3: [{"source": "timeout_and_pending_policy.md", "snippet": "pending", "score": 1.0}], max_steps=5)
    async def decide(messages):
        return Investigator.validate_decision(responses.pop(0))
    monkeypatch.setattr(investigator, "_decide", decide)
    result = asyncio.run(investigator.investigate({"id": "t1", "payment": "pending"}, []))
    assert result["recommendation"] == "human_review"
    assert len(result["tool_trace"]) == 2
    assert result["policy_citations"] == ["timeout_and_pending_policy.md"]
