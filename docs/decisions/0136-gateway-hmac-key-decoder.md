# ADR 0136: give Gateway HMAC key decoding one owner

- **Status:** Implemented in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

`Settings` decoded the provider-account-scope and Sites-delegation HMAC keys
in separate properties. Both use strict Base64 decoding and accept only
32–4096 decoded bytes; only their purpose-specific labels and downstream
identity policies differ.

## Decision

- `key_config.load_base64_hmac_key` owns strict Base64 decoding and the shared
  decoded-length bound.
- Callers supply a purpose label so each existing error message remains
  specific to its setting.
- Keep absent-key behavior, key-ID requirements, and each HMAC use at their
  current owners.
- Test both Settings paths against the shared decoder and guard against local
  Base64 decoding logic returning to either property.

## Consequences

The common secret-format boundary has one implementation. HMAC values remain
hidden in Settings representations and purpose-specific authorization behavior
is unchanged.

## Evidence

Focused HMAC, account-scope, and Sites-delegation tests pass (34 tests). The
full Gateway suite passes (620 passed, 26 skipped), package boundaries pass
(32 tests), compileall and `git diff --check` pass. Gateway graph: 67 modules /
193 edges, acyclic. Exact-head CI follows after push.
