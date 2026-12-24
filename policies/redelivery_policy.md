# Redelivery policy

Redeliver when payment is captured, the merchant has a completed artifact, and the buyer receipt is absent or unknown. Send the original artifact bytes and verify the buyer receipt task ID and SHA-256 digest before marking delivery complete. A lost acknowledgement is uncertain: read the buyer receipt before retrying, and keep the delivery operation key stable.
