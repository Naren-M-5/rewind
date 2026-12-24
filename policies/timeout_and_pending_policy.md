# Timeout and pending policy

A transport timeout means the result is unknown, not failed. Read the provider and local operation record before retrying. Pending, unknown, or partially refunded payment states block refund and redelivery decisions that depend on capture. An unresolved operation older than the configured retry window goes to human review; do not mint a new request ID to bypass that guard.
