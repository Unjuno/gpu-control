# ADR 0207: Share bounded text validation across authorization envelopes

Status: accepted

## Context

Paid and credit authorization verifiers each implemented the same text rule:
one to 256 characters, no ASCII control characters, and no leading or trailing
whitespace. The duplicate checks could drift across the two signed-envelope
trust boundaries.

## Decision

`gpu_gateway.authorization_text.is_authorization_text` owns the shared
predicate. Each verifier retains its own field naming, error type, and error
message.

## Consequences

- Both authorization verifiers apply the same text boundary.
- Existing text acceptance and error behavior remain unchanged.
- The predicate is covered for length, control characters, outer whitespace,
  and non-ASCII text.
