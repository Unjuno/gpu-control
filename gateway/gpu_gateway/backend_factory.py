"""Compose enabled provider adapters for a Gateway worker process."""
from __future__ import annotations

from .config import Settings
from .registry import default_registry


def build_backends(settings: Settings, registry=None) -> dict:
    """Construct registered adapters, retaining disabled ones for recovery.

    The registry owns provider metadata and adapter factories; this module
    owns worker composition. Existing RunPod jobs remain recoverable when new
    RunPod submissions are disabled.
    """
    entries = default_registry() if registry is None else registry
    return {
        name: entry.factory(settings)
        for name, entry in entries.items()
        if name != "runpod" or settings.runpod_factory
    }
