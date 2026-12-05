# ADR 0256: make the registered RunPod endpoint authoritative

## Status

Accepted for A236. Implementation and all nine exact-head CI checks pass at
`c49882a45d961a931ba2cb536c4f56cc534dbae0`.

## Context

The Sites provider configuration and plan use
`RUNPOD_SERVERLESS_ENDPOINT_ID`, while the Modal relay separately hardcoded a
RunPod endpoint ID. A configuration change could therefore make the plan name
one endpoint while the relay sent requests to another. The same endpoint ID is
also intentionally repeated in repository-state policy as a governance
constraint.

## Decision

`workloads/registry.json` owns `runpod_canary.provider_resource_id`. Generate
the Worker and Modal registries from that source. The Modal relay uses its
generated value, and Sites relay mode refuses a configured endpoint mismatch
with `RUNPOD_RELAY_ENDPOINT_MISMATCH`. Policy copies remain explicit, but
tests require them to match the registered value.

## Consequences

- Plan selection and relay dispatch use one workload-owned endpoint identity.
- A stale or mistaken Sites setting fails closed before relay execution.
- Governance policy remains reviewable without becoming a second runtime
  configuration source.
- This source change does not prove that the configured endpoint exists or
  matches the live RunPod account. No provider account state was changed.
