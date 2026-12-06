# ADR 0200: Give Gateway settings validation explicit domain owners

Status: accepted

## Context

`Settings.validate()` was the single validation entry point, but its body
combined unrelated groups: client IP policy, public/OIDC URLs and persistent
storage, resource limits, signing-key integrity, provider evidence
credentials, and provider execution configuration. The method's size made it
harder to locate an invariant and encouraged future changes to accumulate in a
single undifferentiated block.

## Decision

Keep `Settings.validate()` as the stable public validation operation and make
it delegate, in the original order, to private methods for client IP policy,
endpoint/storage settings, resource limits, signing keys, provider evidence,
and provider execution. Move each contiguous rule group without changing its
expressions, error messages, or order. `Settings.from_environment()` continues
to call `validate()` once after constructing the same settings value.

## Consequences

- Existing consumers continue to call the same `validate()` method.
- A failure still reports the first invalid condition in the prior order.
- Cryptographic key parsing and provider-specific predicates retain their
  existing owners and validation semantics.
- An AST contract protects the ordered composition; behavioral tests remain
  responsible for the individual conditions.
- The grouping is private to `config.py`; no new public configuration API or
  compatibility wrapper is introduced.
