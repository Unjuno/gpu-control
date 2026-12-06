# ADR 0193: Give candidate-receipt signing-key ID normalization one owner

- **Status:** accepted
- **Date:** 2026-12-02
- **Scope:** Gateway candidate-receipt private-key configuration

## Context

`Settings.validate()` and `Settings.candidate_receipt_signer()` independently
combined the legacy singular key ID with the configured key-ID tuple and
removed duplicates while preserving order. The implementations were identical
but could drift: startup might accept a different set from the signer later
selected for a provider.

## Decision

`Settings._configured_candidate_receipt_signing_key_ids` is the sole
normalization owner. Startup validation and provider-specific signer selection
consume that property. It preserves the singular compatibility value first,
then the tuple order, while removing duplicate IDs. An architecture test
requires this field-specific `dict.fromkeys` normalization to have one owner
and requires both `validate()` and `candidate_receipt_signer()` to consume it.

## Consequences

- Existing order, compatibility, duplicate-elimination, and error semantics
  remain unchanged.
- A targeted test covers multiple provider IDs and a repeated identifier.
- This is source-level configuration ownership; it does not inspect private
  key values or hosted secret state.
