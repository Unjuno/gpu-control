# ADR 0395: Give artifact metadata digest syntax one owner

## Status

Accepted

## Context

Artifact storage already validates digests through `artifact_identity`, but the
public Gateway `ArtifactMetadata` model independently referred to the generic
hex pattern. This made the same artifact-specific rule visible at two layers.

## Decision

`artifact_identity.ARTIFACT_SHA256_FIELD_PATTERN` owns the SHA-256 syntax for
Gateway artifact metadata. `ArtifactMetadata` uses it, while non-artifact
fingerprints and external artifact contracts keep their own domain meaning.

## Consequences

- Metadata schema validation and artifact storage share one artifact digest
  owner.
- The accepted wire format remains exactly 64 lowercase hexadecimal digits.
- No other SHA-256 field is merged into the artifact contract by resemblance
  alone.
