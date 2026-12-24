-- REWIND analytics queries
-- Each block starts with `-- QUERY: <name>` and is executed by run_analytics.py.

-- QUERY: case_outcomes
-- A case is a task. Failure is a terminal merchant failure with no artifact;
-- outcomes are read from the deterministic engine decision snapshot.
WITH grouped AS (
    SELECT
        CASE json_extract(body, '$.decision.action')
            WHEN 'refund' THEN 'refund'
            WHEN 'redeliver' THEN 'redelivery'
            WHEN 'review' THEN 'human_review'
            ELSE 'none_or_unresolved'
        END AS outcome,
        CASE WHEN json_extract(body, '$.fulfillment') = 'failed'
                  AND json_extract(body, '$.merchant_terminal') = 1
                  AND COALESCE(json_extract(body, '$.artifact'), '') = ''
             THEN 1 ELSE 0 END AS is_failure
    FROM tasks
)
SELECT
    COUNT(*) AS total_cases,
    SUM(is_failure) AS failure_cases,
    ROUND(100.0 * SUM(is_failure) / NULLIF(COUNT(*), 0), 2) AS failure_rate_pct,
    SUM(CASE WHEN outcome = 'refund' THEN 1 ELSE 0 END) AS refund,
    SUM(CASE WHEN outcome = 'redelivery' THEN 1 ELSE 0 END) AS redelivery,
    SUM(CASE WHEN outcome = 'human_review' THEN 1 ELSE 0 END) AS human_review
FROM grouped;

-- QUERY: operation_retry_detection
-- The operations table has a unique request key. This windowed view still
-- surfaces repeated task/action rows if imported or migrated data contains them.
WITH ranked AS (
    SELECT key, task_id, kind, status, created,
           COUNT(*) OVER (PARTITION BY task_id, kind) AS requests_for_action,
           ROW_NUMBER() OVER (PARTITION BY task_id, kind ORDER BY created, key) AS request_number
    FROM operations
)
SELECT key, task_id, kind, status, created, requests_for_action, request_number
FROM ranked
WHERE requests_for_action > 1 OR request_number > 1
ORDER BY task_id, kind, request_number;

-- QUERY: payment_execution_delivery_mismatches
-- These buckets separate provider payment state from merchant execution and
-- buyer receipt state, rather than assuming one state implies the others.
SELECT
    CASE
        WHEN json_extract(body, '$.payment') IN ('pending', 'unknown', 'partial_refund') THEN 'payment_unresolved'
        WHEN json_extract(body, '$.payment') = 'captured'
             AND json_extract(body, '$.fulfillment') = 'failed' THEN 'captured_but_execution_failed'
        WHEN json_extract(body, '$.payment') = 'captured'
             AND json_extract(body, '$.fulfillment') = 'completed'
             AND json_extract(body, '$.delivery') <> 'delivered' THEN 'completed_but_not_delivered'
        WHEN json_extract(body, '$.payment') = 'refunded'
             AND json_extract(body, '$.fulfillment') = 'completed' THEN 'refunded_after_completed_work'
        ELSE 'consistent_or_insufficient'
    END AS mismatch_bucket,
    COUNT(*) AS cases
FROM tasks
GROUP BY mismatch_bucket
ORDER BY cases DESC, mismatch_bucket;

-- QUERY: resolution_times
-- Resolution time is measured from task creation to the final recorded event.
-- julianday() makes the calculation portable across SQLite ISO timestamps.
WITH task_times AS (
    SELECT
        t.id,
        julianday(MAX(e.time)) - julianday(json_extract(t.body, '$.created')) AS resolution_days
    FROM tasks AS t
    LEFT JOIN events AS e ON e.task_id = t.id
    GROUP BY t.id
)
SELECT
    COUNT(resolution_days) AS resolved_cases,
    ROUND(AVG(resolution_days) * 24.0, 2) AS average_resolution_hours,
    ROUND(MAX(resolution_days) * 24.0, 2) AS max_resolution_hours
FROM task_times;
