# ADR 0356: Validate Gateway artifact payload types at construction

**Status:** Accepted  
**Date:** 2026-12-05

## Context

Gateway `Observation` now checks that inline artifacts are held in a tuple, but
the tuple's elements were still unchecked at runtime. Its annotation names
`ArtifactPayload`, yet a tuple containing an unrelated object could pass the
contract and fail later when `WorkerArtifactLifecycle` dereferenced fields.
`ArtifactPayload` likewise declared three field types without enforcing them.

## Decision

Require every observation artifact entry to be an `ArtifactPayload`. Validate
that `artifact_id` is a string, `data` is bytes, and `media_type` is a string
when constructing the payload. Leave identifier grammar, media-type syntax,
size limits, uniqueness, and storage policy to the artifact identity and
persistence owners.

## Consequences

- Malformed payload containers and payload fields fail at construction, before
  worker persistence.
- Storage-specific validation remains at the artifact persistence boundary.
- Provider protocol and public artifact response schemas are unchanged.
