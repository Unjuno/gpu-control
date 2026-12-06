# ADR 0260: use the core digest for dynamic OAuth client IDs

## Status

Accepted for A243.

## Context

`LocalOAuth.register_client` derived the stable public OAuth client ID by
serializing sorted redirect URIs and the normalized client name with compact,
sorted-key JSON, then taking the first 48 lowercase hexadecimal characters of
SHA-256. The Python control package already owns the same canonical JSON digest
through `gpu_control.canonical_json.sha256_digest`.

## Decision

Use the core digest for the existing client ID input object and retain the
`mcp_` prefix and 48-character truncation. A literal integration-test vector
protects the persisted identity from accidental changes. The AST architecture
contract requires `register_client` to call the shared digest and rejects
local JSON/SHA-256 reimplementations in that method.

The validated inputs are strings and lists of strings, so using the shared
finite-number rejection does not alter accepted metadata or output bytes.

## Consequences

- Dynamic OAuth registration and other Gateway fingerprints share one digest
  implementation.
- Client ID values, redirect validation, PKCE, grant handling, persistence,
  and expiry behavior remain unchanged.
