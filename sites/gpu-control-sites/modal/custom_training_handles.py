"""Canonical identity validation for owner-selected Modal training Sandboxes."""
from provider_runtime.lowercase_hex import is_lowercase_hex


_CUSTOM_TRAINING_PREFIX = "custom-training-"


def require_custom_training_handle(value):
    """Return a valid deterministic Sandbox handle or reject it at the boundary."""
    if (not isinstance(value, str) or not value.startswith(_CUSTOM_TRAINING_PREFIX) or
            not is_lowercase_hex(value[len(_CUSTOM_TRAINING_PREFIX):], 32)):
        raise ValueError("invalid_sandbox_handle")
    return value
