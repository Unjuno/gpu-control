"""Authoritative state vocabulary for Gateway-owned experiment runs.

Provider observations and cross-runtime lifecycle contracts have separate state
machines. This module only describes rows owned by the Python Gateway.
"""

from typing import Literal


NONTERMINAL_RUN_STATES = (
    "awaiting_approval",
    "approved",
    "authorized",
    "queued",
    "submitting",
    "submit_unknown",
    "running",
)
TERMINAL_RUN_STATE_VALUES = ("succeeded", "failed", "cancelled", "expired")
TERMINAL_RUN_STATES = frozenset(TERMINAL_RUN_STATE_VALUES)
TERMINAL_RUN_STATES_SQL = ",".join(f"'{state}'" for state in TERMINAL_RUN_STATE_VALUES)
PROVIDER_ACTIVE_RUN_STATES = ("submitting", "submit_unknown", "running")
GATEWAY_RUN_STATE_VALUES = NONTERMINAL_RUN_STATES + TERMINAL_RUN_STATE_VALUES
RUN_CLEANUP_STATE_UNKNOWN = "unknown"
RUN_CLEANUP_STATE_PENDING = "pending"
RUN_CLEANUP_STATE_COMPLETE = "complete"
RUN_CLEANUP_STATE_NOT_REQUIRED = "not_required"
RUN_CLEANUP_STATE_VALUES = (
    RUN_CLEANUP_STATE_UNKNOWN,
    RUN_CLEANUP_STATE_PENDING,
    RUN_CLEANUP_STATE_COMPLETE,
    RUN_CLEANUP_STATE_NOT_REQUIRED,
)
RUN_CLEANUP_SETTLED_STATES = (
    RUN_CLEANUP_STATE_COMPLETE,
    RUN_CLEANUP_STATE_NOT_REQUIRED,
)

TerminalRunState = Literal[*TERMINAL_RUN_STATE_VALUES]
GatewayRunState = Literal[*GATEWAY_RUN_STATE_VALUES]
RunCleanupState = Literal[*RUN_CLEANUP_STATE_VALUES]
