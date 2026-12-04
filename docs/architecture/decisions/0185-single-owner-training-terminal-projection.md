# ADR 0185: One owner for training terminal-state projection

## Status

Accepted for the current Sites source candidate.

## Context

Owner-training status has two paths: a live provider observation returned by
`training_status`, and a persisted run later projected by `training_list` or
`training_status`. Both paths must distinguish provider execution completion
from independently verified cleanup. Duplicating the terminal-to-
`cleanup_pending` rule lets those views drift, as the production list/status
discrepancy demonstrated.

The rule does not make provider cleanup claims authoritative by itself. A
caller must state whether cleanup is verified by its current trusted evidence;
persisted reads require the D1 cleanup marker and a bounded terminal result.

## Decision

`worker/training_run_projection.js` owns the pure projection of terminal
execution evidence into the public training state. `training_tools.js` uses
that projection for live provider replies, and `projectTrainingRun()` uses the
same rule for persisted evidence. The helper accepts a separate
`cleanupVerified` fact and never treats a provider's literal `confirmed` value
as proof when that fact is false.

Durable result validation, cleanup-marker persistence, authorization, and
result/artifact access remain owned by their existing modules. This decision
does not change the MCP schema or claim that the deployed Site has this source.

## Consequences

- Live exact status and owner run-list projection share one terminal-state
  rule.
- Cleanup evidence remains distinct from execution success/failure.
- A provider cleanup claim without trusted verification stays
  `cleanup_pending` and cannot expose result payloads.
- Tests cover the pure rule and both existing integration paths.
- The production discrepancy remains open until the candidate is deployed and
  current run evidence is reconciled.
