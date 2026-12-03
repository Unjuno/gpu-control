# ADR 0147: Core provider-job terminal-state owner

**Status:** Accepted for the source candidate

## Context

`lifecycle.py`, `providers/finalization.py`, and `results.py` each listed the
same four terminal `JobState` values. Their validators describe one lifecycle
state domain, so a newly added terminal state could be accepted in one layer
and rejected in another.

## Decision

`lifecycle.py` owns the immutable private terminal-state set beside `JobState`
and exposes `is_terminal_job_state` as the predicate. Provider result
finalization and result-manifest validation use the predicate instead of
depending on the set representation. An architecture test guards the single
definition and both consumers.

Gateway run states remain a distinct domain with their own owner. This decision
does not merge provider jobs with Gateway orchestration runs.

## Consequences

Changing terminal provider-job membership now has one production edit point.
The existing lifecycle and result contracts retain their behavior and public
schemas; only duplicated internal membership is removed.
