# REWIND Investigation Evaluation

## Metrics

| Metric | Value |
|---|---:|
| Cases | 5 |
| Accuracy | 0.0% |
| Schema validity | 60.0% |
| Tool-call success | 100.0% |
| Average tool calls | 0.8 |
| Average / p50 / p95 latency | 22.963492 / 19.950694 / 41.397189 s |

### Per-category accuracy

| Category | Accuracy |
|---|---:|
| standard_refund | 0.0% |

### Confusion matrix

| Expected \ Predicted | refund | redelivery | human_review |
|---|---:|---:|---:|
| refund | 0 | 0 | 3 |
| redelivery | 0 | 0 | 0 |
| human_review | 0 | 0 | 0 |

## Failure Analysis

Use this section to classify retrieval misses, skipped SQL checks, unsupported ambiguity resolution, or prompt-injection handling failures.

| Case | Expected | Predicted | Root cause category | Suggested fix |
|---|---|---|---|---|
| std_refund_01 | refund | invalid | schema/tool failure | Inspect tool trace and tighten validation/policy retrieval for this scenario. |
| std_refund_02 | refund | human_review | decision mismatch | Inspect tool trace and tighten validation/policy retrieval for this scenario. |
| std_refund_03 | refund | human_review | decision mismatch | Inspect tool trace and tighten validation/policy retrieval for this scenario. |
| std_refund_04 | refund | invalid | schema/tool failure | Inspect tool trace and tighten validation/policy retrieval for this scenario. |
| std_refund_05 | refund | human_review | decision mismatch | Inspect tool trace and tighten validation/policy retrieval for this scenario. |
