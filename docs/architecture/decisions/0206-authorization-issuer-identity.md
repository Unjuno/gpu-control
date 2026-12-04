# ADR 0206: Give authorization issuer IDs one lexical owner

Status: accepted

## Context

Paid authorization verification, credit authorization verification, and paid
authorization persistence each repeated the same bounded issuer-ID grammar.
Paid and credit signing-key IDs also embed the issuer in the same grammar.
Drift at any of these trust boundaries could make a verified issuer differ
from the issuer accepted by persistence or key scoping.

## Decision

`gpu_gateway.authorization_issuer` owns the issuer-ID syntax and exact
predicate. Both verifiers compose their purpose-specific key-ID pattern from
the same grammar, and paid authorization persistence calls the predicate.
Authorization IDs and unrelated provider/artifact identifiers stay separate.

## Consequences

- Issuer IDs are validated consistently before signature trust and persistence.
- The accepted 1–64 ASCII character range remains unchanged.
- Field-specific authorization errors and signing-key namespaces remain owned
  by their verifiers.
- No persisted record, credential, or authorization policy changes.
