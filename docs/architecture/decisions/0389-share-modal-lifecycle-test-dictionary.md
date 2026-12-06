# ADR 0389: Share the Modal lifecycle test dictionary double

## Status

Accepted

## Context

Five Modal lifecycle test modules each implemented the same in-memory
`get`/`put` dictionary double, including `skip_if_exists` behavior. One custom
training lifecycle suite was not included in the routine Modal CI test step.
Repeated fakes could drift and give different tests different claim semantics.

## Decision

Use `test_modal_support.FakeModalDict` for those lifecycle tests. Keep the
helper under a `test_` filename so Modal runtime source discovery excludes it.
The architecture test prevents local `put` fakes from returning in those
consumers. Include the custom training lifecycle and architecture tests in the
Modal CI step.

## Consequences

- The five suites share one deterministic in-memory claim behavior.
- The fake explicitly does not claim to simulate Modal Dict durability or
  concurrency; those guarantees remain covered by service-specific contracts.
- No deployed runtime, provider, resource, or persistence behavior changes.
