# Duplicate webhook policy

Webhook payloads are notifications, not financial truth. Deduplicate verified events by provider event ID, but reconcile authoritative PayPal order and capture state on every delivery or retry. A duplicate, delayed, or reordered webhook must not create a second capture or refund and must not overwrite a stronger reconciled state.
