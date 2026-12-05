# ADR 0017: Keep authenticated owner ID syntax in one policy module

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** syntax validation for the authenticated Sites owner identifier.

## Context

GitHub App connection, Google Colab connection and operation storage, training
authorization, RunPod relay, and the provider adapter each carried the same
owner-ID regular expression. A change to the accepted Sites subject format
could make otherwise shared owner records incompatible across routes.

The repeated syntax predicate does not authenticate a caller. Authentication
and owner binding remain responsibilities of the MCP request and provider
authorization boundaries.

## Decision

1. `worker/owner_identity.js` is the only owner of the accepted Sites owner-ID
   syntax and exports `isValidOwnerId`.
2. Runtime consumers use that predicate while retaining their own failure
   codes and authorization semantics.
3. The architecture check rejects copied owner-ID syntax expressions outside
   the policy module.
4. Do not fold run IDs, fingerprints, GitHub numeric user IDs, provider key
   IDs, or other identifiers into this rule merely because they are also
   strings. Their formats and trust meanings are distinct.

## Consequences

- A format change now has one runtime authority and one automated regression
  guard.
- The shared helper does not grant identity, authenticate requests, or replace
  route-specific owner checks.
- Identifier types with different format or trust semantics remain separate.

## Revisit when

- Sites changes the canonical owner-subject format; or
- caller authentication begins to return a typed owner identity that can make
  downstream syntax revalidation unnecessary.
