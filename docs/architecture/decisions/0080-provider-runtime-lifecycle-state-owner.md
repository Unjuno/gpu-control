# ADR 0080: Use generated lifecycle states in the packaged provider runtime

## Status

Accepted

## Context

`contracts/provider-lifecycle-states.json` already owned provider observation
states and generated bindings for the Worker and Modal adapter. The separately
packaged Python provider runtime's `Observation` value still hard-coded the
same four accepted states, so a provider result could drift from the adapter's
contract.

## Decision

Generate a provider-runtime-local binding from the lifecycle-state contract
and have `provider_runtime.contracts.Observation` validate against
`PROVIDER_OBSERVATION_STATES` from that binding. Keep the copy generated because
the provider runtime is a packaged boundary and cannot import the Modal
composition layer.

## Consequences

- Worker, adapter, and provider-runtime state acceptance derive from one JSON
  contract.
- The provider runtime remains independent of the adapter composition module.
- CI freshness and runtime tests catch stale generation and unknown states.
