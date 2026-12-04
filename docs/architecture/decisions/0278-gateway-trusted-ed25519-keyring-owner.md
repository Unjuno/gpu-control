# ADR 0278: Give Gateway trusted Ed25519 key-ring parsing one owner

**Status:** Superseded by ADR 0334

This decision records the original extraction. Before release, a later source
inventory found that `Settings` and all runtime callers use `key_config.py`,
while this module has no callers. ADR 0334 retires the unused parallel parser
and records the current owner.
**Date:** 2026-12-04

## Context

`Settings` parsed four independent trusted public-key JSON maps for provider
evidence, candidate receipts, paid authorization, and credit authorization.
Each repeated the same structural bounds, PEM encoding checks, and Ed25519
type validation. The key-ID grammars and error text differed by trust domain.

## Decision

`trusted_ed25519_keyring.py` owns bounded JSON object loading, PEM size and
ASCII checks, public-key parsing, and Ed25519 type validation for these
configuration key rings. `Settings` keeps the domain-specific key-ID patterns
and passes the existing domain label so established error messages remain
stable. Signing-key parsing, trust-policy binding, and signed-envelope
verification remain with their existing owners.

## Consequences

- One parser enforces the shared maximum of 16 keys, maximum PEM length of
  8192 characters, ASCII PEM encoding, and Ed25519 public-key type.
- Four domain key-ID grammars remain visible at their configuration owners and
  are not combined into a broad pattern.
- Tests cover each domain's successful parse and domain-specific invalid JSON,
  key ID, PEM, and key-type errors. An AST guard prevents the former inline
  parsing loops from returning; Gateway CI runs both contracts.
- No key values, trust domains, signing behavior, or runtime provider behavior
  change.
