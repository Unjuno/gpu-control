# ADR 0388: Share Gateway PKCE S256 challenge derivation

## Status

Accepted

## Context

The external OIDC browser flow encoded an S256 challenge inline. Local OAuth
repeated the same hash and Base64URL operation through a private encoder, and
tests had a third copy. The duplication could let authorization-code creation
and verification disagree after a future change.

## Decision

`gpu_gateway.oauth_pkce.s256_code_challenge` is the single Gateway S256
derivation. External OIDC login and local OAuth token verification use it.
Each flow retains its own verifier creation and validation, state handling,
storage, and error mapping. The architecture test enforces the shared callsites
and the RFC 7636 test vector checks the wire result.

## Consequences

- Both Gateway OAuth flows produce the same canonical unpadded Base64URL
  challenge for the same verifier.
- The former test-only challenge helper is removed; tests use the shared owner
  and a fixed RFC test vector.
- Authorization policy and accepted input behavior remain unchanged.
