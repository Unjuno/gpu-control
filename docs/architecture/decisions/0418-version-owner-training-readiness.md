# ADR 0418: Version the owner-training adapter readiness projection

**Status:** Accepted
**Date:** 2026-12-06

## Context

Sites combines its owner, GitHub installation, budget, and admission state with
the Modal adapter's runtime-profile readiness. Before this decision, Sites
treated any object at `machine_state.owner_selected_training` as an available
adapter capability, then read a few booleans and a profile fingerprint. That
allowed unknown fields or contradictory `ready` and `blocker` claims to cross
the adapter boundary without being detected.

The Sites owner projection and Modal adapter projection are different read
models. The adapter projection must remain small and must not become a second
source for owner identity, monthly budget, or GPU admission policy.

## Decision

`contracts/owner-training-readiness.json` is the single field and blocker
authority for the adapter-owned readiness projection. Its generated Worker and
Modal bindings are checked in CI. Sites accepts only the exact six-field
shape, validates fingerprint syntax and the consistency of `ready` and
`blocker` with the three underlying booleans, and fails closed on any mismatch.
The Modal producer asserts that its projection contains exactly the generated
field set.

Sites remains authoritative for owner identity, GitHub connection, provider
budget, and workspace workload admission. Those values are not added to this
adapter contract.

## Consequences

- A readiness field change must update the canonical contract and its
  conformance tests.
- An old or malformed adapter response blocks owner-selected training with
  `OWNER_TRAINING_ADAPTER_READINESS_UNAVAILABLE` instead of being partially
  trusted.
- This decision does not make the full capabilities response schema strict;
  its tool-specific extension fields remain governed by the MCP result
  envelope and their domain owners.
