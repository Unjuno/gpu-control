# ADR 0033: Give Sites HTTP JSON decoding one owner

- **Status:** accepted; extended to pinned training and provider completion
  bytes in PR #81.
- **Date:** 2026-11-30
- **Scope:** strict UTF-8 decoding and JSON syntax parsing for Sites Worker
  byte inputs, including HTTP request/response bodies, pinned training
  manifests, and provider completion markers.

## Context

`http_request_body.js` and `http_response_body.js` independently decoded
strict UTF-8 and parsed JSON. The body readers have different transport
contracts: requests expose URL-encoded forms and format-specific size errors;
responses support provider-specific byte bounds, cancellation, abort signals,
and stable provider errors. Their byte acquisition must remain separate, but
the underlying text and JSON codec is the same.

## Decision

- `json_codec.js` owns strict UTF-8 byte decoding and JSON syntax parsing.
- Request and response readers delegate to that codec. Other contracts that
  first acquire bounded bytes and then require strict UTF-8/JSON syntax use the
  same codec; they retain their domain-specific shape, canonicality, identity,
  and error checks.
- The request reader continues to return any valid JSON value and preserves
  native syntax/decoder errors for its callers.
- The response reader continues to require a top-level object and translates
  parse, decoding, and shape failures to its caller-provided stable error.
- Each transport boundary retains its byte limits, body cancellation and
  missing-body semantics. URL-encoded form parsing remains in the request
  boundary.
- The Worker architecture check prevents covered consumers from adding local
  fatal UTF-8/JSON decoders. It does not require persisted D1 JSON strings or
  ordinary JSON text to use a byte codec.

## Consequences

- One implementation now defines strict UTF-8 and JSON syntax behavior for
  covered byte inputs while transport acquisition and domain-specific
  responsibility stay local.
- JavaScript `JSON.parse` accepts duplicate object keys using the last value;
  this codec does not claim duplicate-key rejection. Contracts requiring
  rejection need a separately verified parser or a different runtime.
- Persisted D1 JSON and text-only configuration parsing remain local because
  they have different acquisition and corruption contracts. Strictly decoded
  manifest locks and canonical provider completion markers remain domain
  validated after using the shared syntax codec.

## Revisit when

- A caller requires duplicate-key rejection or a different JSON value shape;
  or
- request/response streaming semantics change in a way that suggests the
  transport readers themselves can safely share a deeper byte-stream owner.
