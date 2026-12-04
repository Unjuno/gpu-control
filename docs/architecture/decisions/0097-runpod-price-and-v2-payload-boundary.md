# ADR 0097: separate RunPod price evidence from REST v2 operations

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

`runpod_pricing.py` owned short-lived catalog price evidence and its validation,
but also imported REST v2 Pod creation and response validation. This made a
pricing authority depend directly on one transport's wire contract.

## Decision

`runpod_pricing.py` remains the authority for normalized catalog price
evidence. `runpod_v2_pricing.py` composes that evidence with REST v2 create and
response contracts. The shared RunPod lifecycle calls the explicit v2
composition module. The existing `runpod_pricing` function names remain as
lazy compatibility entry points for callers that already import them.

## Consequences

- Catalog price evidence no longer imports a versioned REST module.
- REST v2 payload and response behavior has a transport-specific composition
  owner.
- Existing imports and provider behavior remain compatible.
- The boundary guard and parity assertions prevent direct v2 coupling from
  returning to the price-evidence module.
