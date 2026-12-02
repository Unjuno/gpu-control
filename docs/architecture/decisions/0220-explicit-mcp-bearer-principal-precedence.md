# ADR 0220: Give an explicit MCP bearer token principal precedence

Status: accepted

## Context

The MCP Worker supports two authentication transports: the ChatGPT Sites
identity header and owner-bound OAuth bearer tokens for other MCP clients. The
HTTP boundary previously selected the Sites header whenever it was present,
even if the same request also carried an explicit bearer token for a different
owner. That made the authenticated principal depend on header presence instead
of the caller's explicit authorization credential.

## Decision

When an `Authorization` header is present, validate it as the GPU Control MCP
OAuth bearer and use that principal. An invalid, expired, or unrecognized
bearer must fail authentication and must not fall back to a Sites identity
header. Use the Sites identity adapter only when no `Authorization` header was
sent. Continue applying the same one-owner allowlist to either transport.

## Consequences

- Conflicting authentication signals cannot silently select the Sites owner.
- Existing ChatGPT Sites requests without an Authorization header retain their
  current behavior.
- The change does not prove that the hosting platform protects
  `oai-authenticated-user-id` from a request that supplies no bearer token.
  A324 remains open pending platform integrity evidence or an authenticated
  non-owner spoof test.
