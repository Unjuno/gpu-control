"""Canonical identity validation for owner-selected Modal training Sandboxes."""
import re


_CUSTOM_TRAINING_HANDLE = re.compile(r"custom-training-[a-f0-9]{32}")


def require_custom_training_handle(value):
    """Return a valid deterministic Sandbox handle or reject it at the boundary."""
    if not isinstance(value, str) or _CUSTOM_TRAINING_HANDLE.fullmatch(value) is None:
        raise ValueError("invalid_sandbox_handle")
    return value
