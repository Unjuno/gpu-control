"""Shared lexical bounds for Gateway experiment-prepare inputs."""

MAX_COST_USD_PATTERN = r"^(?:0|[1-9][0-9]{0,2})(?:\.[0-9]{1,6})?$"

IDEMPOTENCY_KEY_MIN_LENGTH = 8
IDEMPOTENCY_KEY_MAX_LENGTH = 128
IDEMPOTENCY_KEY_PATTERN = r"^[a-zA-Z0-9_.:-]+$"

