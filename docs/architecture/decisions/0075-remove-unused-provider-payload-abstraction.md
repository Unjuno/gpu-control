# ADR 0075: Remove the unused Modal provider artifact payload type

## Status

Accepted

## Context

The provider-only Modal runtime exported `ArtifactPayload` and included an
`artifacts` tuple on `Observation`. Repository-wide call-site inspection found
no construction or consumption of either value in this package. Kaggle and
Hugging Face provider results carry artifact references through their existing
result contracts; the separate local Gateway has a real byte-payload
`ArtifactPayload` used by its storage lifecycle.

## Decision

Remove only the unused type and field from `sites/gpu-control-sites/modal`'s
provider runtime API. Keep the Gateway artifact payload contract unchanged.

## Consequences

- Modal provider observations expose only the state and result data their
  callers consume.
- A future provider needing inline artifact bytes must introduce that contract
  with a real producer, consumer, and bounded persistence path.
- This is an internal package cleanup; no repository caller depended on the
  removed names.
