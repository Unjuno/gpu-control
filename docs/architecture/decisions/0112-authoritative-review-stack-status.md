# ADR 0112: record review stacks separately from release state

## Status

Accepted for the A229 documentation correction.

## Context

`docs/STATUS.md` described PR #72 as the latest candidate targeting `main`,
although GitHub showed it based on PR #80's stack-07 branch. PR #81 was based
on #72, while PR #82 was a parallel candidate based directly on stack-07.
Treating one PR as a single latest candidate obscured which changes each branch
actually contained and could encourage an invalid merge/release conclusion.

## Decision

Record the current open PR topology as a separate, timestamped source-review
snapshot. Describe branch ancestry, draft/open state, and exact-head checks from
GitHub. Keep source review, merge state, hosted Sites deployment, and provider
readiness as distinct facts. Refresh the snapshot whenever release decisions
depend on it; do not use it as a substitute for the permanent release matrix or
historical architecture records.

## Consequences

- Reviewers can see whether a candidate includes another PR before evaluating
  or integrating it.
- A branch being mergeable or having passing checks does not imply deployment
  or product acceptance.
- The snapshot is intentionally time-sensitive and must be refreshed before
  future merge or release operations.
