# ADR 0134: give Gateway public-key maps one configuration owner

- **Status:** Implemented in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

`Settings` independently parsed four configured Ed25519 public-key maps for
provider evidence, candidate receipts, paid authorization, and credit
authorization. Each repeated JSON object limits, key-ID matching, bounded PEM
validation, and Ed25519 type checks. These operations have one security
meaning; only the purpose-specific key-ID grammar and configuration label
differ.

## Decision

- `ed25519_key_config.load_ed25519_public_key_map` owns JSON parsing, the
  16-entry limit, purpose-specific key-ID matching, 8192-character PEM bound,
  ASCII/PEM parsing, and Ed25519 enforcement.
- Each `Settings` property supplies its own key-ID grammar and purpose label.
- Keep provider, receipt, paid, and credit key namespaces distinct; do not
  combine their trust domains or issuer policies.
- Test the parser's malformed, oversized, wrong-ID, wrong-PEM, and wrong-key
  cases, and guard that all four `Settings` owners delegate to it.

## Consequences

- A shared security invariant has one implementation and one focused test
  owner while each authority keeps its own key-ID semantics.
- Existing accepted configuration and error messages remain unchanged.
- Private-key parsing, key-to-identity binding, and authorization policy stay
  with their existing owners.

## Evidence

Focused configuration and authorization suites pass (108 tests before the
final owner guard); the full Gateway and package-boundary suites pass (647
passed, 26 skipped). Gateway graph: 67 modules / 193 explicit edges, no
cycles. The new focused suite is in Gateway CI.
