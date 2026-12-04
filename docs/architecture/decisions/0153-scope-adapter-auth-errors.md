# ADR 0153: Scope adapter authentication errors to request verification

- **Status:** accepted for the PR #81 source candidate.
- **Date:** 2026-12-01
- **Scope:** authenticated Modal provider-adapter HTTP error boundary.

## Context

The adapter wrapped request verification and provider execution in one exception
handler. Built-in `ValueError`, `PermissionError`, and `FileExistsError` were
therefore always mapped to invalid authentication or replay responses, even
when an authenticated provider operation raised the same exception type. Generic
artifact/checkpoint exceptions were also reported as generic provider-operation
failures. This obscured the failure class and made the client treat provider
errors as credential errors.

## Decision

1. Treat `ValueError`, `PermissionError`, and `FileExistsError` as delegation
   errors only before the request tool is verified.
2. Preserve typed `AdapterError` codes after verification; map other provider
   exceptions to bounded operation errors without returning exception text.
3. Record only the authenticated tool name, a contract-allowlisted error code,
   and exception type in the internal operation-failure log. Never log the
   exception message or credential data.
4. Map artifact/checkpoint operation failures to the stable
   `artifact_retrieval_failed` HTTP contract and the public
   `ARTIFACT_RETRIEVAL_FAILED` category.

## Consequences

Provider failures can no longer masquerade as invalid adapter credentials.
Artifact failures remain distinguishable while error responses and logs stay
bounded. Provider-specific authentication-expiry classification still depends
on each adapter returning or raising an explicit typed provider error; it is
not inferred from arbitrary exception text.

## Revisit when

The provider adapters expose additional stable typed errors for credential
expiry, provider resource absence, or transient observation failures.
