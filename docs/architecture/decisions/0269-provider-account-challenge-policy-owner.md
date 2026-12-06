# ADR 0269: Give provider account challenge validation one domain owner

**Status:** Superseded by [ADR 0367](0367-remove-unused-provider-challenge-implementation.md)
**Date:** 2026-12-03

## Context

The Gateway `Store` normalized and hashed provider-created challenge JSON while
also persisting account leases and run intents. This mixed a security policy
for untrusted adapter input with SQL persistence. The challenge policy rejects
secret-like field names and bounds both encoded bytes and recursive traversal
before the challenge can be persisted or used for recovery.

## Decision

Move the challenge policy to
`canonical_provider_account_challenge` in
`provider_account_challenge.py`. Store call sites consume its normalized value
and digest; the helper has no database or persistence responsibilities. Remove
the Store-only digest helper, which was used only by tests, and have tests
exercise the domain owner directly.

## Consequences

- Challenge validation, normalization, and identity hashing have one explicit
  owner separate from SQL transaction and lease lifecycle code.
- The 16 KiB limit, depth limit, secret-key patterns, tuple/list traversal,
  canonical bytes, and persisted digest remain unchanged.
- Provider challenge data remains untrusted and rejected values still fail
  closed before persistence.

## Verification

Fixed digest, secret-like key rejection, size/depth bounds, lease recovery,
and submission-intent contracts validate the helper and its callers. An AST
ownership guard prevents the policy from returning to `Store`.
