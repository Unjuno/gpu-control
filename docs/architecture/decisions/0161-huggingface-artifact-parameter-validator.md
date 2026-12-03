# ADR 0161: one validator for immutable Hugging Face artifact parameters

**Status:** Accepted for the source candidate

## Context

The Modal adapter's plan validation and the Hugging Face ZeroGPU backend each
repeated the exact four-field parameter shape and the same repository ID,
revision, path, and SHA-256 patterns. Only their repository allowlists and
boundary error responses differ.

## Decision

Use `provider_runtime/artifact_parameters.py` as the sole owner of the shared
shape and lexical checks. The adapter plan and ZeroGPU backend pass their own
allowlisted repository collection and retain their existing error handling.
Space identity, run binding, size limits, Hub privacy, immutable-revision
verification, and downloaded-content checksum checks remain with their
respective owners.

## Consequences

Changes to the shared parameter shape or patterns now have one runtime
validator across the adapter and evaluation backend. The boundaries preserve
their distinct authorization and artifact-lifecycle responsibilities. Tests
guard the validator's exact-field/allowlist behavior, its two callers, and its
inclusion in the packaged provider runtime.
