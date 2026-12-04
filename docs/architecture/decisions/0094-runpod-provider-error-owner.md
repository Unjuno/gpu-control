# ADR 0094: give shared RunPod errors a provider-neutral owner

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

`RunPodV2Error` was defined in `runpod_v2.py` and imported by shared time,
pricing, occupancy, reconciliation, result, network-volume, and lifecycle
modules, as well as REST v1 code. This made the REST v2 transport module the
accidental authority for failures shared by both API versions.

## Decision

`runpod_errors.py` owns the canonical `RunPodError` type. Provider modules use
that name directly. `runpod_v2.RunPodV2Error` remains an identity-preserving
alias and the package continues to export it, so existing exception catches
and imports keep working. An architecture test prevents provider modules from
importing that versioned exception symbol.

## Consequences

- Shared provider failures no longer depend on the REST v2 module for their
  exception type.
- Existing callers catch the same class object under the old name.
- REST clients, payload schemas, and status translation remain in their
  version-specific owners; this decision does not merge their wire contracts.
