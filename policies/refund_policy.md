# Refund policy

Refund only when PayPal reconciliation confirms a captured payment and the merchant has a terminal failure with no committed artifact. A timeout, missing webhook, or unknown payment state is not proof of failure. Partial refunds remain pending and require human review. Before any refund, use the existing operation record and the stable request ID for the task; never create a second refund operation for an uncertain request.
