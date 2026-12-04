# ADR 0325: Give training provider observations one persistence owner

## Status

Accepted

## Context

`training_plan_state.js` projected owner-visible plan state and also validated,
bounded, and persisted provider observations and terminal results. The read path
and the external-provider write path have different invariants: reads compose
authorization, admission, budget readiness, and the public state projection;
writes enforce provider-result shape, artifact identity, monotonic observations,
and compare-and-swap persistence. Keeping both in one module made the state
projection import the provider write contract and encouraged tools to depend on
an incidental shared module.

## Decision

`training_plan_state.js` owns owner-scoped training state projection and the
approved-plan read. `training_provider_observations.js` owns provider result
validation and all writes of provider observations and terminal results.
`training_tools.js` consumes the write owner directly. Neither owner imports the
other. The existing generated lifecycle vocabularies, persisted schema, result
shape, monotonicity rules, and SQL compare-and-swap conditions remain unchanged.

## Consequences

- Provider-supplied results cross one validation and persistence boundary.
- Read projection no longer depends on provider observation write logic.
- Future lifecycle changes can update the provider write policy without
  entangling owner-visible readiness and authorization projection.
- Worker architecture CI enforces the dependency direction and direct tool
  integration.
