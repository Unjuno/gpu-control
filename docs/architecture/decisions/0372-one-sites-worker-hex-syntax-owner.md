# ADR 0372: Use one Sites Worker lowercase-hex syntax owner

## Status

Accepted

## Context

The Sites Worker already has `hex.js` for exact-length lowercase-hex values and
regex fragments. Several active modules still carried the same character class
locally, spelling it `[a-f0-9]`; the architecture guard only searched for the
opposite order and incorrectly reported one owner. Some local `$`-terminated
regular expressions also accepted a trailing newline.

## Decision

Use `hex.js` predicates or generated fragments for exact hex syntax. Domain
modules retain compound identifier structure and non-hex constraints. Expand
the architecture guard to reject either common lowercase-hex class ordering in
Worker runtime modules outside `hex.js`.

## Consequences

- GitHub OAuth state, provider-adapter IDs, and training artifact digests use
  the same strict lowercase-hex predicate.
- MAP checkpoint and ZeroGPU request IDs compose the canonical fragments while
  keeping their domain-specific separators, prefixes, and suffixes.
- Newline-suffixed values are rejected as malformed exact identifiers.
- The guard detects the equivalent character-class orderings, closing the
  lexical loophole found during source review.
