# ADR 0271: Give authorization ID and issuer syntax canonical owners

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

RunPod account-lease persistence and its coordinator repeated the same bounded
authorization-ID expression. Paid and credit authorization verifiers repeated
the issuer expression, while paid-authorization storage and trusted-key
configuration repeated both issuer and namespaced key-ID syntax. These values
are security bindings: inconsistent parsing between verification, persistence,
and configuration can make an identifier valid at one boundary and invalid at
another.

## Decision

`authorization_id.py` owns the existing 1-to-128-character authorization ID
grammar. `authorization_issuer.py` owns the existing 1-to-64-character issuer
grammar and exports its unanchored pattern for composing namespaced paid/credit
signing-key IDs. Lease persistence, lease orchestration, paid authorization
storage, paid/credit verifiers, and paid/credit trusted-key configuration use
these owners. The distinct Sites delegation grant ID, provider evidence key ID,
and policy-version grammars remain separate because they have different
contracts.

## Consequences

- The RunPod lease path and signed paid/credit authorization paths have one
  lexical definition for each shared identity concept.
- Existing accepted values, case sensitivity, length limits, and key namespace
  captures are preserved.
- Fixed positive/negative boundary cases and a source guard prevent local copies
  from returning.
- No database migration, serialized value, authorization trust decision, or
  public API changes.

## Verification

Gateway contracts cover issuer boundaries, paid/credit key IDs, lease and
storage consumers, and the existing signed envelope behavior. The ownership
test is included in the Gateway API contract job.
