# ADR 0073: One authority for provider-adapter plan fields

## Status

Accepted

## Context

The Sites Worker and Modal adapter exchange one versioned, owner-bound
provider-adapter plan. The Modal adapter rejected unknown or missing top-level
fields, while the Worker checked selected values but did not enforce the same
field set. This allowed the two ends to disagree about the envelope shape.

## Decision

`sites/gpu-control-sites/contracts/provider-adapter-plan.json` owns the
version-2 plan's top-level field set. The generator emits bindings for the
Worker and Modal adapter. Each side rejects missing or unknown fields against
that set. Domain-specific value validation remains with the owning runtime;
this contract does not merge distinct plan and result models or imply that
Worker validation replaces the Modal adapter's authoritative submit checks.

## Consequences

- Adding or removing an envelope field requires changing the canonical
  contract, regenerating both bindings, and updating cross-runtime tests.
- CI detects stale generated files.
- Nested/provider-specific value constraints remain separate and are still
  tracked as open A10 work.
