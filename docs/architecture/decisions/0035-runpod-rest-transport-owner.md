# ADR 0035: Give RunPod direct REST transport one owner

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-30
- **Scope:** direct RunPod queue and management REST calls in the Sites Worker.

## Context

`RunpodV2Client.request()` and `managementRequest()` target separate RunPod
origins, but duplicated the same timeout lifecycle, manual redirect rejection,
status-to-error mapping, bounded retry-after parsing, bounded JSON reading, and
network-error normalization. Changes to this shared safety behavior could
therefore drift between execution and management calls.

The signed Modal relay is a distinct transport with owner-bound request
signing, adapter authentication, and its own error projection. It must not be
collapsed into unauthenticated direct REST behavior.

## Decision

- `fetchProviderJson()` inside `runpod_provider.js` owns the bounded direct
  REST request lifecycle for both RunPod origins.
- The owner applies one configured timeout through response-body reading,
  disables redirects, cancels unexpected response bodies, maps HTTP failures to
  stable `RunpodProviderError` codes, preserves bounded `Retry-After`, and
  delegates bounded object parsing to `http_response_body.js`.
- Callers retain ownership of URL/path validation, method, request body,
  expected success status, and provider-specific endpoint semantics.
- Relay mode continues through `relayRequest()` and the signed provider adapter;
  it does not use the direct REST helper.
- The helper does not retry requests or change submission idempotency, cost
  estimates, endpoint policy, or timeout values.

## Consequences

- A timeout, redirect, malformed response, status failure, or network error has
  one direct-REST normalization path across queue and management operations.
- Distinct origins and success contracts remain explicit at call sites.
- Provider retries remain controlled by the existing lifecycle/reconciliation
  protocol; this transport helper cannot create a second provider job.

## Validation

`runpod_provider.test.js` verifies direct queue and management calls share the
same bounded HTTP error mapping, while relay routing remains covered
separately. The test does not call RunPod or Modal.
