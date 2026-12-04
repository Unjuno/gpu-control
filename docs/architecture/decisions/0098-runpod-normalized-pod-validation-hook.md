# ADR 0098: validate normalized RunPod Pods through the active adapter

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The shared RunPod lifecycle validated every normalized Pod with the REST v2
network-volume shape. REST v1 normalizes the same trusted information into
`networkVolumeId`, `networkVolumeDataCenterId`, `volumeMountPath`, and
`dataCenterId`. The v2-only check therefore rejected valid v1 status and
ambiguous-create recovery evidence, and did not verify the v1 volume fields.

## Decision

The shared lifecycle calls an overridable `_validate_pod_with_pricing` hook.
The base implementation retains the REST v2 contract. `RunPodV1Adapter`
validates the common normalized Pod identity and pricing, then checks the v1
normalized network-volume identity and mount fields against trusted evidence.
Both ordinary create and inherited recovery/status paths use that hook.

## Consequences

- REST v1 and v2 keep their distinct wire schemas and normalized volume fields.
- Shared lifecycle sequencing remains centralized while provider-version
  validation stays at the adapter boundary.
- Tests cover successful v1 submit/status validation and rejection of a
  mismatched volume identity.
