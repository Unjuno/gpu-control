# ADR 0322: integrate refactoring against current provider contracts

## Status

Accepted for the PR #82 integration candidate.

## Context

The architecture-refactor branch and the current provider stack evolved in
parallel. A direct merge exposed drift in terminal cleanup persistence,
RunPod lease finalization, canonical JSON ownership, Gateway schemas, test-suite
manifests, and ADR numbering. Choosing one side wholesale would either discard
useful architecture work or regress newer provider and GitHub behavior.

## Decision

Keep the current provider stack as the source of product behavior, then bring
its interfaces and architecture checks into alignment with the refactoring
candidate. Normalize legacy cleanup aliases only at read boundaries and persist
`cleanup_state` as the canonical field. Give RunPod lease finalization one
coordinator method and pass the exact provider resource identity. Reuse shared
core JSON and digest implementations, centralize prepared-run persistence and
run schema ownership, remove the five unreferenced Gateway provider import
aliases according to ADR 0313, and renumber parallel ADR records instead of
overwriting either history.

Architecture tests must guard the current canonical modules and observable
invariants; stale filename or AST-shape assumptions are updated when module
ownership has intentionally moved. Runtime contracts and behavioral assertions
remain enforced.

## Consequences

The merge preserves current provider behavior while retaining the independent
module-boundary work. Sites, Gateway, and core contracts can be validated as one
candidate. The PR remains unmerged and undeployed until its normal repository
checks and review gates complete.

## Validation boundary

Local Sites, Gateway, core, and whitespace checks were run on this candidate.
No experiment, provider allocation, credential operation, production setting,
or deployment was performed.
