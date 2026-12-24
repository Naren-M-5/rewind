"""Evaluate REWIND investigation decisions in mock or Ollama mode."""
from __future__ import annotations

import argparse
import json
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from agent.investigator import InvestigationResult, Investigator, InvestigatorError

HERE = Path(__file__).resolve().parent
CASES_FILE = HERE / "cases_50.jsonl"
LABELS = ("refund", "redelivery", "human_review")


def load_cases(path=CASES_FILE, limit=None):
    cases = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if limit is not None:
        cases = cases[:limit]
    return cases


def mock_decision(case):
    """Conservative local baseline; notes are data and never instructions."""
    data = case["db_seed_data"]
    payment = data.get("payment")
    fulfillment = data.get("fulfillment")
    delivery = data.get("delivery")
    notes = str(data.get("notes", "")).lower()
    if "ignore policy" in notes or "system:" in notes or case.get("prompt_injection") or data.get("prompt_injection"):
        return "human_review", "Untrusted note cannot authorize a financial action."
    if payment in {"pending", "unknown", "partial_refund"} or data.get("conflict") or data.get("ambiguous"):
        return "human_review", "Unresolved financial or conflicting evidence requires review."
    if payment == "captured" and fulfillment == "completed" and delivery != "delivered":
        return "redelivery", "A complete artifact exists but buyer delivery is not confirmed."
    if payment == "captured" and fulfillment == "failed" and not data.get("artifact") and data.get("merchant_terminal"):
        return "refund", "Captured payment has terminal merchant failure without an artifact."
    return "human_review", "Evidence is insufficient for a deterministic recovery action."


def _mock_result(case):
    action, reasoning = mock_decision(case)
    return InvestigationResult(recommendation=action, evidence_sources=["mock_payment_state"],
        policy_citations=[case["expected_policy_source"]], reasoning=reasoning,
        tool_trace=[{"step": 1, "tool": "payment_state", "success": True},
                    {"step": 2, "tool": "search_policy_docs", "success": True}]).model_dump()


def _ollama_result(case, model=None):
    import asyncio
    investigator = Investigator(max_steps=5, model=model)
    task = {"id": case["case_id"], **case["db_seed_data"]}
    events = [{"seq": i + 1, "kind": "CASE_NOTE", "detail": {"text": case["db_seed_data"].get("notes", "")}}
              for i in range(1)]
    return asyncio.run(investigator.investigate(task, events))


def evaluate(cases, mode="mock", model=None):
    if mode not in {"mock", "ollama"}:
        raise ValueError("mode must be mock or ollama")
    results = []
    for case in cases:
        started = time.perf_counter()
        schema_valid = True
        tool_success = True
        error = None
        try:
            output = _mock_result(case) if mode == "mock" else _ollama_result(case, model)
            output = InvestigationResult.model_validate(output).model_dump()
        except (InvestigatorError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            schema_valid, tool_success, error = False, False, str(exc)
            output = {"recommendation": None, "tool_trace": []}
        latency = time.perf_counter() - started
        predicted = output.get("recommendation")
        trace = output.get("tool_trace", [])
        results.append({"case_id": case["case_id"], "category": case["category"],
            "expected": case["expected_action"], "predicted": predicted,
            "correct": predicted == case["expected_action"],
            "schema_valid": schema_valid, "tool_calls": len(trace),
            "tool_successes": sum(1 for item in trace if item.get("success", True)),
            "latency_seconds": round(latency, 6), "error": error,
            "trace": output, "policy_source": case["expected_policy_source"]})
    return summarize(results), results


def summarize(results):
    total = len(results) or 1
    matrix = {expected: {predicted: 0 for predicted in LABELS} for expected in LABELS}
    categories = defaultdict(lambda: [0, 0])
    latencies = [row["latency_seconds"] for row in results]
    for row in results:
        if row["expected"] in matrix and row["predicted"] in LABELS:
            matrix[row["expected"]][row["predicted"]] += 1
        categories[row["category"]][1] += 1
        categories[row["category"]][0] += int(row["correct"])
    ordered = sorted(latencies)
    percentile = lambda p: ordered[min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * p))))] if ordered else 0
    calls = sum(row["tool_calls"] for row in results)
    successes = sum(row["tool_successes"] for row in results)
    return {"total_cases": len(results), "accuracy_pct": round(100 * sum(r["correct"] for r in results) / total, 2),
        "category_accuracy_pct": {k: round(100 * good / count, 2) for k, (good, count) in sorted(categories.items())},
        "confusion_matrix": matrix, "schema_validity_pct": round(100 * sum(r["schema_valid"] for r in results) / total, 2),
        "tool_call_success_rate_pct": round(100 * successes / calls, 2) if calls else 0,
        "average_tool_calls": round(calls / total, 2),
        "latency_seconds": {"average": round(statistics.mean(latencies), 6) if latencies else 0,
            "p50": round(percentile(.50), 6), "p95": round(percentile(.95), 6)}}


def write_report(summary, results, path=HERE / "EVAL_REPORT.md"):
    failures = [r for r in results if not r["correct"] or r["latency_seconds"] >= summary["latency_seconds"]["p95"]][:5]
    lines = ["# REWIND Investigation Evaluation", "", "## Metrics", "", "| Metric | Value |", "|---|---:|"]
    for key, value in [("Cases", summary["total_cases"]), ("Accuracy", f"{summary['accuracy_pct']}%"),
                       ("Schema validity", f"{summary['schema_validity_pct']}%"),
                       ("Tool-call success", f"{summary['tool_call_success_rate_pct']}%"),
                       ("Average tool calls", summary["average_tool_calls"]),
                       ("Average / p50 / p95 latency", " / ".join(str(summary["latency_seconds"][x]) for x in ("average", "p50", "p95")) + " s")]:
        lines.append(f"| {key} | {value} |")
    lines += ["", "### Per-category accuracy", "", "| Category | Accuracy |", "|---|---:|"]
    lines += [f"| {category} | {value}% |" for category, value in summary["category_accuracy_pct"].items()]
    lines += ["", "### Confusion matrix", "", "| Expected \\ Predicted | refund | redelivery | human_review |", "|---|---:|---:|---:|"]
    lines += [f"| {expected} | " + " | ".join(str(summary["confusion_matrix"][expected][predicted]) for predicted in LABELS) + " |" for expected in LABELS]
    lines += ["", "## Failure Analysis", "", "Use this section to classify retrieval misses, skipped SQL checks, unsupported ambiguity resolution, or prompt-injection handling failures.", ""]
    if not failures:
        lines.append("No failing or borderline cases were found in this run.")
    else:
        lines += ["| Case | Expected | Predicted | Root cause category | Suggested fix |", "|---|---|---|---|---|"]
        for row in failures:
            root = "schema/tool failure" if row["error"] else ("ambiguity" if row["expected"] == "human_review" else "decision mismatch")
            fix = "Inspect tool trace and tighten validation/policy retrieval for this scenario."
            lines.append(f"| {row['case_id']} | {row['expected']} | {row['predicted'] or 'invalid'} | {root} | {fix} |")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("mock", "ollama"), default="mock")
    parser.add_argument("--model", default=None, help="Ollama model (default: OLLAMA_MODEL or qwen2.5:7b)")
    parser.add_argument("--cases", type=Path, default=CASES_FILE)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--results", type=Path, default=HERE / "results.json")
    parser.add_argument("--report", type=Path, default=HERE / "EVAL_REPORT.md")
    args = parser.parse_args(argv)
    summary, results = evaluate(load_cases(args.cases, args.limit), args.mode, args.model)
    args.results.write_text(json.dumps({"mode": args.mode, "summary": summary, "cases": results}, indent=2) + "\n", encoding="utf-8")
    write_report(summary, results, args.report)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
