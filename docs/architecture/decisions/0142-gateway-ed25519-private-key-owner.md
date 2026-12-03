# ADR 0142: Give Gateway Ed25519 private-key parsing one owner

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

Gateway configuration parsed Ed25519 private-key PEM independently for
candidate-receipt signing and provider-evidence signing. The provider-evidence
envelope builder repeated the same parsing and key-type check a third time.
The three call sites used different established error messages, and the
provider-evidence boundary exposes `ProviderEvidenceError` rather than raw
`ValueError`.

## Decision

`ed25519_private_key.py` is the single production owner of private PEM parsing
and Ed25519 private-key type validation. Callers provide their existing
invalid-PEM and invalid-type messages. The provider-evidence builder translates
the owner's `ValueError` into its public `ProviderEvidenceError`; configuration
continues to expose `ValueError`.

Signing authorization, trusted public-key parsing, key-ID policy, signature
verification, and key-pair matching remain at their existing domain owners.
The parser introduces no new size, encoding, or algorithm rules.

## Consequences

- Each Gateway private-key caller uses the same PEM parser and type check.
- Existing caller error categories and messages remain intact.
- An AST architecture contract fails if production code adds another direct
  `load_pem_private_key` call.
- Tests cover valid Ed25519 material, malformed PEM, and a different key type.
- `cryptography` remains responsible for the underlying PEM format.
