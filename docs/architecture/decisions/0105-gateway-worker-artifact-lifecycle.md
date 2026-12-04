# ADR 0105: give Gateway Worker artifacts one lifecycle owner

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The Gateway Worker validated provider artifact payloads, generated persisted
artifact metadata, applied a retention TTL, and periodically queried run rows
to prune expired and orphaned files. Those operations are one lifecycle but
were mixed into the queue and provider orchestration class.

## Decision

`WorkerArtifactLifecycle` owns artifact-result validation and persistence plus
the scheduled retention/prune operation. It receives the existing Store,
Settings, and injected clock. Worker calls `prune_due` before queue processing;
recovery calls `persist_result_artifacts` when processing an observation.
`ArtifactStore` remains the lower-level filesystem authority, while the
lifecycle module owns the Gateway-specific integration and retention policy.

## Consequences

- Worker scheduling no longer imports filesystem storage or artifact limits.
- Submission/recovery orchestration delegates result artifact persistence to
  the lifecycle owner.
- Artifact TTL and prune cadence have one Gateway integration owner.
- Tests cover artifact tool access, storage pruning, lifecycle cadence, and the
  architectural delegation boundary.
