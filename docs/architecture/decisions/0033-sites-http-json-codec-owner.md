# ADR 0033: Give Sites HTTP JSON decoding one owner

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-30
- **Scope:** UTF-8 decoding and JSON syntax parsing for Sites HTTP request and
  response bodies.

## Context

`http_request_body.js` and `http_response_body.js` independently decoded
strict UTF-8 and parsed JSON. The body readers have different transport
contracts: requests expose URL-encoded forms and format-specific size errors;
responses support provider-specific byte bounds, cancellation, abort signals,
and stable provider errors. Their byte acquisition must remain separate, but
the underlying text and JSON codec is the same.

## Decision

- `json_codec.js` owns strict UTF-8 byte decoding and JSON syntax parsing.
- Request and response readers delegate to that codec.
- The request reader continues to return any valid JSON value and preserves
  native syntax/decoder errors for its callers.
- The response reader continues to require a top-level object and translates
  parse, decoding, and shape failures to its caller-provided stable error.
- Each transport boundary retains its byte limits, body cancellation and
  missing-body semantics. URL-encoded form parsing remains in the request
  boundary.
- The Worker architecture check prevents request/response modules from adding
  local JSON or fatal UTF-8 decoders.

## Consequences

- One implementation now defines strict UTF-8 and JSON syntax behavior for
  HTTP bodies while transport-specific responsibility stays local.
- JavaScript `JSON.parse` accepts duplicate object keys using the last value;
  this codec does not claim duplicate-key rejection. Contracts requiring
  rejection need a separately verified parser or a different runtime.
- The guard covers these two HTTP boundaries. Other JSON parsing in the Worker
  remains intentionally domain-specific and is not covered by this decision.

## Revisit when

- A caller requires duplicate-key rejection or a different JSON value shape;
  or
- request/response streaming semantics change in a way that suggests the
  transport readers themselves can safely share a deeper byte-stream owner.
