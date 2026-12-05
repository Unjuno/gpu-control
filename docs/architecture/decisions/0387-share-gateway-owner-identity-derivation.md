# ADR 0387: Share Gateway owner identity derivation

## Status

Accepted

## Context

`owner_identity.py` already defined the persisted SHA-256 derivation from an
issuer and subject. Local authentication and owner migration used it, while
external OIDC verification repeated the formula inline. A future change to the
persisted owner-key format could therefore split users across authentication
and migration paths.

## Decision

External OIDC verification must call `owner_identity_digest`, the same owner as
local authentication and migration. The Gateway architecture contract names
all three consumers and rejects a local hash implementation.

## Consequences

- Existing owner identifiers remain byte-for-byte compatible.
- Authentication and migration cannot silently diverge in owner-key format.
- OIDC signature, claim validation, scopes, and public errors remain owned by
  `ExternalOIDC`.
