"""Canonical state vocabulary for persisted Gateway experiment runs."""

TERMINAL_RUN_STATES = frozenset({"succeeded", "failed", "cancelled", "expired"})
