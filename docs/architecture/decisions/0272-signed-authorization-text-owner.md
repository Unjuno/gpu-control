# ADR 0272: Give signed authorization text one lexical owner

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

The paid and credit authorization verifiers each implemented the same text
acceptance rule: one to 256 characters, no ASCII control characters, and no
leading or trailing whitespace. The rule applies to envelope fields at both
signature-verification boundaries. Separate copies can drift and accept
inconsistent claims.

## Decision

`authorization_text.py` owns `is_authorization_text`. Both verifiers call this
predicate and retain their domain-specific exception types and field-specific
messages. The shared helper owns only lexical acceptance; field presence,
signed schema, identity, provider, and plan validation remain with each
verifier.

## Consequences

- Paid and credit signed-envelope text fields share one exact grammar.
- Existing accepted values and failure semantics are preserved.
- Fixed boundary vectors and an ownership guard prevent the two validators
  from diverging.
- Provider evidence keys, general application strings, and other text
  contracts remain separate because they have different meanings.

## Verification

Boundary cases cover missing/non-string values, empty input, outer whitespace,
control characters, Unicode text, and the 256-character limit. Existing paid
and credit signature, revocation, and plan-binding tests validate the callers.
