# ADR 0354: Generate Gateway provider observation states

**Status:** Accepted  
**Date:** 2026-12-05

## Context

The provider observation state vocabulary is authoritative in
`sites/gpu-control-sites/contracts/provider-lifecycle-states.json` and was
generated for Worker and the Modal provider runtime. Gateway's stable
`Observation` contract separately hardcoded the same four accepted states,
allowing that boundary to drift from the shared lifecycle definition.

Gateway observations intentionally carry additional inline artifact and
candidate-receipt fields. They are a Gateway-owned shape and must not be
collapsed into the provider-runtime contract or made to import the Modal
adapter.

## Decision

Extend the existing lifecycle generator to emit the Python contract module into
Gateway as well as Worker and Modal. Gateway's `Observation` imports only the
generated `PROVIDER_OBSERVATION_STATES` tuple. Keep its richer shape,
normalization boundary, and error behavior local to Gateway. Register a focused
Gateway conformance test in the API-contract CI suite.

## Consequences

- One JSON authority now defines provider observation state names for all
  three runtimes.
- Gateway retains its adapter-independent observation shape and does not
  depend on Modal runtime code.
- Generator freshness and Gateway CI manifest checks prevent unnoticed drift
  or an untested module.
- Result payload and cleanup vocabularies remain separate because their
  ownership and compatibility semantics differ.
