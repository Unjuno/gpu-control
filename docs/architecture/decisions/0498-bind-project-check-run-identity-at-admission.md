# ADR 0498: Bind Project Checks run identity at admission

- **Status:** accepted in source; exact-head PR CI passed; independent security
  review remains unavailable because the review launcher rejected the target
  worktree before scanning.
- **Date:** 2026-12-06
- **Scope:** the owner-admitted Project Checks command through its public receipt.

## Context

`command.validate_event` validated the source request, GitHub control SHA,
workflow run ID, and issue comment identity, but returned only the source
request. The CLI runner then reread the validated SHA and run ID from the
environment to build the receipt base. This left admission and the receipt's
identity binding in separate representations and made the composition root
repeat reads of values whose validity had already been established.

## Decision

Return a frozen `AdmittedCheck` from command admission. It carries the
validated source request and exact control SHA, workflow run ID, and comment
ID. It supplies the source-request view and the fixed receipt binding. The
runner consumes this admission result for staging, execution identity, and
receipt publication instead of rereading the control SHA or run ID.

## Consequences

- The run identity used for an execution and its receipt comes from one
  validated value.
- `command.py` owns the transition from an untrusted event/environment to an
  admitted immutable command result.
- The source, metrics, public receipt, and CLI contracts remain unchanged.
- The guard covers direct runner references to the validated environment
  keys; it does not claim a general Python data-flow proof.
