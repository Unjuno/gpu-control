# ADR 0155: Require terminal cleanup for local run outputs

- **Status:** accepted for the PR #81 source candidate.
- **Date:** 2026-12-01
- **Scope:** owner-visible result and artifact projection for local Sites runs.

## Context

`experiment_status` exposed a persisted result and artifact reference whenever
cleanup was confirmed, even if the same D1 row still said `running`. The run
list already marked output available only for a succeeded, cleanup-confirmed
run. Thus inconsistent persisted rows could disclose incomplete output and the
two read models did not share the lifecycle condition.

## Decision

1. The canonical lifecycle JSON explicitly partitions provider observation
   states into terminal and nonterminal sets; its generator rejects missing,
   overlapping, or unknown classifications. `run_output_policy.js` requires
   membership in the terminal set and `cleanup_state=confirmed` before status
   exposes stored results.
2. Successful output and artifact availability additionally require
   `state=succeeded`; the list and status use the same predicate.
3. Confirmed terminal failure diagnostics remain available in status. Artifact
   metadata remains limited to successful runs, matching the artifact reader.
4. The persisted D1 state remains authoritative; this projection does not
   reconcile a provider or change a run state.

## Consequences

An active `running` record cannot expose saved result payloads or artifact
metadata even if its cleanup field is inconsistent. The list and status agree
on successful artifact/result availability. Provider reconciliation and cleanup
behavior are unchanged.

## Revisit when

The run-output contract changes to expose validated partial results or
artifacts from failed/cancelled runs; such a change must define a distinct
availability field and provider evidence requirements.
