# ADR 0283: Give Gateway terminal run states one owner

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

Gateway's four terminal experiment-run states were repeated in the service,
MCP API, worker and recovery paths, owner migration, artifact filtering,
Sites delegation, provider lease finalization, Store slot release, and backup
SQL construction. A drift could make one subsystem consider a run terminal
while another continued to reserve, expose, back up, or clean it up.

## Decision

`run_state.py` owns `TERMINAL_RUN_STATES`. Gateway runtime consumers and the
backup SQL builder import that definition. The public MCP state enum and the
static database-role SQL remain explicit external/database contracts; an
architecture test verifies that both contain exactly the canonical terminal
states. Python core provider-job states remain a separate domain vocabulary.

## Consequences

- Gateway terminal-state membership has one runtime authority.
- Backup SQL is rendered from that authority instead of a second Python list.
- MCP and SQL compatibility remain visible and fail CI if they drift.
- Existing persisted state values and API behavior do not change.
