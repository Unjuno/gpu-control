# ADR 0408: Centralize RunPod REST HTTP transport

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-05.

## Context

The REST v1 and v2 clients duplicated fixed-origin request construction,
authorization headers, bounded response reads, HTTP/network error mapping,
204 handling, and JSON decoding. Keeping these mechanics duplicated risks
version drift in a shared security boundary. The clients do have real version
differences: create/action authorization, error-detail disclosure, success
response shape, and version-specific Pod normalization.

## Decision

`runpod_http_transport.py` owns the shared request transport and bounded JSON
I/O. Each versioned client supplies its fixed base URL, response shape, and
error-detail field policy and continues to own request authorization and
version-specific lifecycle/schema behavior. V2 secret-bearing create requests
can suppress provider error detail through an explicit per-request flag.

The existing private `_request` methods remain as version-specific policy
boundaries for callers and tests. No generic HTTP framework is introduced.

## Consequences

- Fixed-origin transport behavior has one implementation.
- V1 continues to accept any JSON value and uses `message`, `detail`, then
  `error` from error objects, trimming the selected text.
- V2 continues to require object success responses and only exposes `detail`;
  secret-bearing create failures suppress that detail.
- V1 create authorization and V2 create/action admission rules remain local to
  their respective clients.

## Validation

Run both client contracts, RunPod lifecycle and architecture suites, then the
Python suite and exact-head PR checks. No live RunPod calls, credentials,
resources, or provider settings are used.
