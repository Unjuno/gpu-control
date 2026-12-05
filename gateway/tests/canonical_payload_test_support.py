"""Canonical bytes for test-only signed Gateway payloads."""

from gpu_control.canonical_json import canonical_json


def canonical_payload_bytes(value: object) -> bytes:
    """Encode payload bytes through the production canonical JSON owner."""
    return canonical_json(value).encode("ascii")
