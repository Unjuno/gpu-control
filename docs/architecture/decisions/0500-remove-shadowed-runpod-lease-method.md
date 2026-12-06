# ADR 0500: Remove the shadowed RunPod lease completion method

- **Status:** accepted in source; Gateway and root Python suites pass, and the
  targeted Codex Security review reports no findings (partial coverage noted
  in the progress log).
- **Date:** 2026-12-06
- **Scope:** Gateway RunPod account-lease coordinator only.

## Context

`RunPodAccountLeaseCoordinator` declared `finish_pre_submission_abort` twice.
Python retains only the later class-body definition, so the earlier copy was
dead source that could mislead reviewers about which implementation executes.
The effective implementation atomically closes a proven never-submitted lease
with its terminal run record.

## Decision

Keep the later implementation and remove the shadowed definition. Add an AST
architecture test requiring exactly one method definition in the coordinator.
Do not change the lease-store transaction, call sites, or lifecycle behavior.

## Consequences

- The coordinator has one visible implementation for this operation.
- Future duplicate definitions fail the Gateway run-state architecture test.
- This is a source-cleanup change; it does not establish provider or hosted
  runtime behavior.
