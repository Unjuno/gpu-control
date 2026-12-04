"""Provider-neutral failures shared by the RunPod REST adapters."""

from __future__ import annotations


class RunPodError(RuntimeError):
    """Raised when RunPod data or operations violate the provider contract."""
