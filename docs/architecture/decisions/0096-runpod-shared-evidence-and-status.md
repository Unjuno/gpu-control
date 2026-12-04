# ADR 0096: own shared RunPod evidence and status outside REST v2

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The common lifecycle and REST v1 code imported trusted image-publication and
completion-launch value objects from the REST v2 module. The same module also
owned status translation for normalized Pod mappings. Those concepts are
consumed across API versions and do not describe v2 wire format.

## Decision

`runpod_contracts.py` owns `PublishedImageEvidence` and
`RunPodCompletionLaunch`. `runpod_status.py` owns translation from the
normalized RunPod status field to the control-plane lifecycle state. The v2
module re-exports the established class names and `translate_pod_status` as
identity-preserving aliases. Shared lifecycle and v1 code import the neutral
owners directly.

## Consequences

- Shared lifecycle and REST v1 implementation no longer depend directly on
  the REST v2 module for shared evidence or status semantics.
- Existing class imports and status function imports remain compatible.
- REST v1/v2 wire schemas and transport-specific behavior remain separate.
- Tests guard alias identity and prevent shared modules from importing the
  versioned shared names.
