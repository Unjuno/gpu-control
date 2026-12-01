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

TerminalRunState = Literal[*TERMINAL_RUN_STATE_VALUES]
GatewayRunState = Literal[*GATEWAY_RUN_STATE_VALUES]

