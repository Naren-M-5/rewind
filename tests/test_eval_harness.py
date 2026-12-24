from evals.run_eval import evaluate, load_cases


def test_eval_harness_five_case_mock_smoke():
    summary, results = evaluate(load_cases(limit=5), mode="mock")
    assert len(results) == 5
    assert summary["total_cases"] == 5
    assert 0 <= summary["schema_validity_pct"] <= 100
    assert all(row["schema_valid"] for row in results)
