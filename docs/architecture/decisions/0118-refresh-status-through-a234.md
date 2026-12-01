# ADR 0118: refresh project status through A234

## Status

Accepted for the A235 documentation batch.

## Context

`docs/STATUS.md` is the source candidate and current PR state entry point.
After A234, its PR #82 entry still ended at A232 and did not show the selected
four-provider target or Colab-retirement backlog update.

## Decision

Refresh the PR #82 head and change summary to A234 and record the observed
exact-head check result. Preserve the independent topology of PR #81 and #82;
do not imply that either is merged or deployed.

## Consequences

- Readers see the product-scope decision alongside the candidate source state.
- The recorded CI result applies only to the exact recorded SHA.
- Hosted provider readiness and historical Google runtime/session state remain
  distinct and unverified by this documentation update.
