# ADR 0150: Gate results and artifacts on terminal cleanup

- **Status:** accepted and implemented in the PR #81 source candidate.
- **Date:** 2026-12-01
- **Scope:** owner-visible status, result, list, and artifact reads across local and delegated providers.

## Context

The provider adapter can receive a bounded result-shaped payload while a
provider is still running. Hugging Face ZeroGPU may report a pending result
projection during execution. Before this change, the adapter could return that
payload through `experiment_result`, the Sites run list could label a stored
payload available without confirmed cleanup, and local `experiment_status`
could include persisted results and artifact metadata while cleanup was
unknown. The delegated artifact path likewise trusted a saved reference before
checking terminal cleanup. This blurred execution completion, result
availability, and resource cleanup.

## Decision

1. Keep `experiment_status` available while a run is active, but expose state
   and cleanup evidence without forwarding provider result payloads before the
   provider reaches a terminal state.
2. Return `experiment_result` only after the run is terminal and cleanup is
   confirmed. Sites validates this condition even when the authenticated
   adapter response is malformed or stale.
3. Report `result_available=true` in `experiment_list` only when the owner run
   succeeded, cleanup is confirmed, and a result or artifact reference exists.
4. Do not delegate external or historical artifact reads until the persisted
   owner-bound run is terminal and cleanup is confirmed. Keep checksum,
   immutable-reference, and owner checks unchanged.
5. Preserve current run status when cleanup is pending and offer status polling
   on the same run; do not create a replacement run.

## Consequences

Agents can distinguish provider execution state from a finalized result, and
cannot use status/list/artifact routes to bypass cleanup confirmation. The
status route remains useful for polling; detailed running-provider payloads
are intentionally withheld. Existing D1 rows, owner scopes, provider handles,
and artifact formats remain unchanged.

## Revisit when

A provider needs a first-class progress payload while active. Add a bounded,
provider-neutral progress contract with explicit fields rather than exposing
an untyped result object before terminal cleanup.
