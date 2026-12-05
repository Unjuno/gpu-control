# ADR 0373: Validate fixed-length tokens through one Base64URL owner

## Status

Accepted

## Context

The Sites Worker already owns Base64URL byte encoding in `base64url.js`, while
MCP OAuth and GitHub callback boundaries separately repeated fixed character
counts for 32-byte state, PKCE challenges, client IDs, and bearer tokens. A
length/alphabet regex alone can accept noncanonical unused pad bits that decode
to the same bytes.

## Decision

Add `isCanonicalBase64Url(value, byteLength)` to the Base64URL owner. It checks
the decoded byte count and verifies that re-encoding produces the exact input.
Protocol modules keep their token prefixes, token purpose, authorization,
expiry, bounds, and error behavior, and call the shared predicate for the
encoded suffix.

## Consequences

- Fixed-byte OAuth and MCP tokens use one alphabet, length, and canonicality
  rule.
- The existing decoder remains available for callers whose contract is only
  valid unpadded Base64URL decoding.
- Distinct protocol prefixes remain owned by their protocol modules.
- The Worker architecture check rejects duplicate fixed-length regexes.
