# ADR 0375: Give Sites OAuth PKCE challenge derivation one owner

## Status

Accepted

## Context

GitHub App OAuth and MCP OAuth each implemented the same PKCE S256 operation:
encode verifier text as UTF-8, compute SHA-256 bytes, then encode those bytes
as unpadded Base64URL. Keeping that sequence in both flow modules allowed the
security-sensitive protocol transform to drift independently.

## Decision

`worker/oauth_pkce.js` owns PKCE S256 challenge derivation and the RFC 7636
verifier text constraints (43–128 characters from the unreserved verifier
alphabet). It composes the existing `sha256.js` and `base64url.js` codecs.
OAuth flow modules retain authorization state, cookies, scopes, persistence,
and caller-facing errors.

## Consequences

- Both OAuth flows use byte-identical challenge derivation.
- A known-answer test fixes the RFC 7636 challenge vector.
- The architecture check prevents flow modules from adding a second local
  `pkceChallenge` implementation.
- This is an internal Worker refactor; it changes no OAuth URLs, storage schema,
  token format, or external interface.
