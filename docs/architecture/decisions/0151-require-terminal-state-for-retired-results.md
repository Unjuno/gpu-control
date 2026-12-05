# ADR 0151: Require terminal state for retired-provider results

- **Status:** accepted and implemented in the PR #81 source candidate.
- **Date:** 2026-12-01
- **Scope:** owner-scoped reads of saved results from retired delegated providers.

## Context

The Colab retirement path must continue to read eligible historical records
without contacting Google. A legacy nested `machine_state.result` could be
present while the persisted provider state was still `running`. The historical
reader reported the payload as available when cleanup alone said `confirmed`,
which did not meet the current terminal-result contract.

## Decision

1. A saved historical result is available only when the owner-bound persisted
   provider state is terminal, cleanup is confirmed, and a result payload is
   present.
2. Apply this predicate to both `result_available` in status responses and
   the result response itself.
3. Keep the historical read path local to D1/R2. A blocked result must not
   contact the retired provider or create a replacement run.
4. Report `RESULT_NOT_READY` for nonterminal or missing results and
   `CLEANUP_UNCONFIRMED` when cleanup evidence is absent.

## Consequences

Legacy compatibility cannot expose result-shaped data from an active run even
if a stale or malformed record claims cleanup. Existing terminal, clean
historical results remain readable, and current run state remains pollable.

## Revisit when

A retired provider's historical result format needs a separate, explicitly
verified terminal-state projection. Do not weaken the terminal-and-cleanup
predicate to accommodate unverified payloads.
