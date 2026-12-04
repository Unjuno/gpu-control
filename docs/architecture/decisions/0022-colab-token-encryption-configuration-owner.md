# ADR 0022: Keep Colab token-encryption readiness in the connection owner

- **Status:** superseded by [ADR 0142](0142-authoritative-colab-retirement.md).
  This record describes the former Colab OAuth implementation and is not a
  current runtime configuration contract.
- **Date:** 2026-11-29
- **Scope:** Sites Worker Google Colab OAuth setup and callback configuration.

## Context

`google_colab_connection.js` owns validation and use of the Colab token
encryption key, including the exact 256-bit AES-GCM key contract. The OAuth
setup route independently tested only whether the raw binding was nonempty,
and the callback route checked only OAuth-client settings. This split allowed
an invalid key to appear ready and let callback processing proceed toward token
exchange before discovering that credentials could not be stored.

## Decision

1. `googleColabConnectionConfigured(env)` is the single readiness predicate
   for OAuth setup and callback routes. It validates the callback settings and
   the decoded encryption key length through the connection owner.
2. Other runtime modules must not read `GOOGLE_COLAB_TOKEN_ENCRYPTION_KEY`
   directly. The Worker architecture guard enforces this boundary.
3. Both routes fail closed before D1 access when the connection is
   misconfigured. Token encryption and OAuth protocol behavior remain owned by
   `google_colab_connection.js`.

## Consequences

- Configuration readiness matches the key accepted by the encryption path.
- Routes no longer contain their own secret-presence interpretation.
- Invalid configuration is rejected before state reads or writes.

## Revisit when

- Setup and callback require different encryption-key lifecycles; or
- the connection moves to a typed configuration object with an equivalent
  single validated owner.
