# ADR 0181: Keep changing pull request state live

- **Status:** Accepted
- **Date:** 2026-12-01
- **Scope:** repository documentation for release and review state

## Context

The current status page copied the Draft PR head, review state, and exact-head
CI results. A documentation-only commit that refreshed that page advanced the
PR head immediately, leaving the page to report a stale current revision. The
same circular update would recur after every documentation-only commit.

## Decision

- GitHub's PR page is the live authority for a PR's current head, review
  decision, and checks.
- `docs/STATUS.md` records the product-code revision and a dated release-state
  snapshot. It may identify the PR and base relationship, but labels exact
  head/check/review observations with the snapshot at which they were read.
- Exact CI run IDs and detailed batch evidence stay in the progress log or the
  relevant PR checks as dated evidence. No document claims that a prior result
  is the current check state.
- Deployment and provider behavior continue to require their own dated live
  evidence; source and PR state do not imply deployment.

## Consequences

- A docs-only commit no longer makes the status page's claimed current PR head
  stale by construction.
- A reader follows the linked PR for current review and CI, while the status
  page remains the compact source/product/deployment snapshot.
- Historical check IDs remain traceable without duplicating volatile state as
  if it were still current.
