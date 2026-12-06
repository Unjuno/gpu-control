# ADR 0253: refresh project review topology from GitHub

## Status

Accepted for the A233 documentation batch.

## Context

`docs/STATUS.md` is the repository's current source-candidate and review-state
entry point. After A230–A232, its PR #82 row still showed an older head and
only A226–A228. The file also states that PR #81 and #82 are parallel, so
neither candidate's changes may be described as present in the other.

## Decision

Refresh the PR topology, head SHAs, Draft/open states, and exact-head CI
results directly from GitHub. State explicitly that these are source
candidates, that PR #81 is stacked on #72, and that PR #82 is parallel on
stack-07. Keep hosted deployment and provider-account readiness separate.

## Consequences

- Readers can identify the current candidate branch and its actual parent
  without treating a prior source snapshot as current.
- CI success remains scoped to the exact recorded commit and does not imply
  merge, deployment, MCP exposure, or provider readiness.
- This snapshot must be refreshed again before a later release decision.
