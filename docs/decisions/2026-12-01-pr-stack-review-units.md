# ADR 0126: expose the accumulated refactor as ordered review units

- **Status:** Accepted for review organization; stack not yet merged
- **Date:** 2026-12-01
- **Decision owners:** repository maintainers

## Context

PR #72 accumulated a linear sequence of architecture batches. At head
`0fb74c57633866b856cf420bee4462a4b3c24b89`, it contained 457 commits and 548
changed files (34,663 additions / 15,679 deletions) against `main`. GitHub's PR
Files changed view is limited at 300 files, preventing focused review of the
whole candidate.

The commits are ordered and later batches build on earlier repository state.
Arbitrarily rebasing or squashing them into unrelated independent branches
would risk losing the exact tested history and could conceal dependencies.

## Decision

Keep the original commit ancestry and expose consecutive ranges as a stack:

| Stage | Pull request | Base | Head | Changed files |
| --- | --- | --- | --- | ---: |
| 1 | #74 | `main` | `codex/gpu-control-refactor-stack-01` | 77 |
| 2 | #75 | stack-01 | `codex/gpu-control-refactor-stack-02` | 143 |
| 3 | #76 | stack-02 | `codex/gpu-control-refactor-stack-03` | 107 |
| 4 | #77 | stack-03 | `codex/gpu-control-refactor-stack-04` | 122 |
| 5 | #78 | stack-04 | `codex/gpu-control-refactor-stack-05` | 110 |
| 6 | #79 | stack-05 | `codex/gpu-control-refactor-stack-06` | 110 |
| 7 | #80 | stack-06 | `codex/gpu-control-refactor-stack-07` | 57 |
| 8 | #72 | stack-07 | `codex/training-cleanup-reconcile` | 97 |

The seven intermediate PRs are Draft. Merge in dependency order, updating
downstream bases as each parent lands on `main`. These ranges are review-sized,
not claims of semantic independence; reviewers must inspect cross-stage
contracts and CI evidence. Do not merge the aggregate against `main` while its
stack parents remain unmerged.

## Consequences

- Each PR's changed-file count is below GitHub's 300-file PR diff limit.
- The existing candidate head and commit ancestry are preserved.
- Checks run per stage; a green check on one stage does not validate another.
- The stack creates coordination overhead and does not itself establish
  security approval, product acceptance, deployment, or release readiness.
- Any failing or unreviewable stage should be corrected in its own stage branch
  and all descendants revalidated before merge.

## Evidence

The PR metadata was queried after creating the stack. Exact-head checks were
green for #74 and #75 at first inspection, while checks for #76–#80 were still
running. PR #72's original nine checks were green before adding this ADR and
the A243 progress entry; the documentation commit must receive fresh checks.
