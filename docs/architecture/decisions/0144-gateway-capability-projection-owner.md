# ADR 0144: Give Gateway capability projection one owner

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

`experiment_api.py` owned both the public MCP tool contract and a large
read-only projection that combines workload configuration, admission policy,
worker health, queue capacity, artifact storage, and provider inventory
evidence. That projection is cohesive, but is not API dispatch or response
envelope policy.

## Decision

Move readiness and provider-capability projection into
`experiment_capabilities.py`, which returns a typed `CapabilityResult`.
`experiment_api.py` retains tool input schemas, invocation, authorization,
and adapts that result to the existing public response envelope. No tool
schema, response field, admission decision, or provider operation changes.

## Consequences

- Capability policy has a single implementation owner and focused module.
- The MCP API remains the owner of the external contract and envelope.
- Existing capability behavior tests remain at the public invocation boundary.
- An architecture guard keeps `_capabilities` as a thin adapter and requires
  the projection builder to remain in its dedicated module.
