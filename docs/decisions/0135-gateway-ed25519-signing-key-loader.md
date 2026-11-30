# ADR 0135: give Gateway Ed25519 signing keys one loader

- **Status:** Implemented in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

Gateway `Settings` loaded and type-checked the candidate-receipt signing key
and worker provider-evidence signing key in separate locations. Both require
the same unencrypted PEM decoding and Ed25519 algorithm check, while their
identity binding and authorization rules are purpose-specific.

## Decision

- Keep `ed25519_key_config.py` as the Gateway owner for Ed25519 key parsing.
- `load_ed25519_private_key` owns PEM decoding, unencrypted-key loading, and
  Ed25519 type enforcement. The caller supplies a purpose label so established
  error messages remain stable without exposing key material.
- Keep signing-key absence rules, key IDs, trusted public-key matching,
  provider scope, and authorization policy in their existing owners.
- Require both Settings signing-key paths to use the shared loader.

## Consequences

The common format/algorithm invariant has one implementation. Distinct key
purposes and trust bindings remain explicit, and public configuration or
cryptographic behavior does not change.

## Evidence

The key-config, candidate-receipt, and provider-evidence suites pass (38
tests). The full Gateway suite passes (617 passed, 26 skipped), package
boundaries pass (32 tests), compileall and `git diff --check` pass. The Gateway
graph is acyclic at 67 modules / 193 edges. Exact-head CI follows after push.
