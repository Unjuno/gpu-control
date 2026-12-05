# ADR 0393: Centralize artifact digest validation

## Status

Accepted

## Context

Artifact reads and Gateway backup verification independently checked artifact
manifest SHA-256 values as lowercase 64-character hex. These checks protect the
same artifact digest contract and could drift despite using the same primitive
hex syntax.

## Decision

`gpu_gateway.artifact_identity` owns `is_artifact_sha256`. Artifact retrieval
and both live-filesystem and archive backup verification use that validator.
Other SHA-256 fields remain with their own domain contracts.

## Consequences

- Artifact storage and backup tools reject the same malformed artifact digest
  values.
- The on-disk representation and backup manifest format do not change.
- Tests guard lowercase, exact-width, and non-hex boundaries and prevent the
  artifact consumers from reintroducing local digest checks.
