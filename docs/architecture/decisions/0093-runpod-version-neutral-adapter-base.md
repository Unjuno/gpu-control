# ADR 0093: name the shared RunPod lifecycle independently of REST version

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

`RunPodV2Adapter` owns the common authorization, pricing, account occupancy,
ambiguous-submit recovery, status, cleanup, and authenticated-result lifecycle
used by the REST v2 adapter and the REST v1 adapter. The REST v1 adapter
inherited this V2-named class and shared its adapter error type. The concrete
HTTP clients and payload normalizers are version-specific; the lifecycle owner
is not.

## Decision

`RunPodAdapter` and `RunPodAdapterError` are the canonical names for the shared
lifecycle and its error contract. V1 and V2-current implementations inherit
the provider-neutral base. The established `RunPodV2Adapter` constructor name
and versioned error names remain identity-preserving aliases because they are
exported by `gpu_control.providers` and existing callers depend on the
inheritance/error identity. REST-specific HTTP clients, payloads, and current
pricing checks stay in their version-specific modules.

## Consequences

- A RunPod REST version change no longer implies a new shared lifecycle type.
- Existing imports, exception catches, and the V1-is-a-subclass-of-V2 alias
  relationship continue to work.
- Provider-specific payload and protocol behavior remains separate; this
  change only names and exposes the already-shared lifecycle authority.
- Public alias identity and the versioned adapter inheritance contract are
  tested to prevent a future split into parallel lifecycle implementations.
