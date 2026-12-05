# ADR 0401: Centralize Ed25519 signing-key label syntax

## Status

Accepted

## Context

Gateway provider-evidence envelopes, candidate receipts, and their configured
trusted key maps repeated the same 1–64 character ASCII signing-key label
grammar. Candidate receipts additionally have a provider/adapter scope prefix;
the label component is still the same contract.

## Decision

`signing_key_identity.py` owns the bounded label pattern and exact-value
predicate. Provider evidence uses the anchored pattern, while candidate
receipt syntax composes the label after its existing signer/provider scope.
Settings uses the same label in both Ed25519 trust maps. A source contract
verifies the single owner and all three consumers. Authorization issuer IDs
and Sites delegation HMAC key IDs remain separate domain contracts.

## Consequences

- Provider-evidence and receipt signing-key labels cannot drift from their
  configured trusted-key map grammar.
- Scoped receipt prefixes, error mapping, key lookup, and authorization policy
  remain unchanged.
- Identical character shapes in unrelated issuer or HMAC-key identifiers do
  not imply shared business meaning and remain separately owned.
