# ADR 0331: One JSON-RPC identifier validator

- **Status:** Accepted
- **Date:** 2026-12-04
- **Decision owners:** Gateway maintainers

## Context

The Gateway validates JSON-RPC request identifiers in protocol dispatch,
header validation, and the HTTP transport's OAuth error response. Each path
must accept string or integer IDs while rejecting booleans (which are Python
integers), nulls, arrays, objects, and floating-point values. The same rule was
implemented three times.

## Decision

`gpu_gateway.protocol.normalize_jsonrpc_identifier()` is the only owner of
that shape rule. Protocol dispatch, header validation, and the transport's
tool-auth error response use it. It returns a valid string/integer unchanged
and returns `None` for invalid values. Since `None` is not a valid JSON-RPC ID,
dispatch uses it as the invalid sentinel.

## Consequences

- JSON-RPC IDs retain their existing accepted/rejected shapes.
- OAuth challenge responses and normal dispatch use the same normalization.
- A Gateway architecture test protects against reintroducing transport-local
  type checks.

## Validation

The full Gateway Python suite passes. No provider, credential, budget,
deployment, or experiment state was changed.
