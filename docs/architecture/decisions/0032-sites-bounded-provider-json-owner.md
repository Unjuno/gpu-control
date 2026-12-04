# ADR 0032: Give bounded Sites provider JSON responses one decoder

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** bounded JSON-object responses from the Sites Modal CPU, RunPod,
  and authenticated provider-adapter clients.

## Context

The three clients already used `http_response_body.js` to enforce response
byte limits, stream cancellation, and abort handling. Each then repeated fatal
UTF-8 decoding, `JSON.parse`, and top-level object validation. Their response
limits, HTTP behavior, timeout rules, and public errors legitimately differ.

## Decision

- `readBoundedJsonObject` in `http_response_body.js` composes the existing
  bounded byte reader with strict UTF-8 decoding, JSON syntax parsing, and
  object-shape validation.
- The Modal, RunPod, and authenticated adapter clients use this function for
  their JSON-object responses.
- Each caller retains its byte limit, provider status policy, abort/cancel
  behavior, and established error codes. Binary responses, Colab's event
  stream, request bodies, and GitHub APIs with array responses remain on their
  specific decoding contracts.
- The Worker architecture check prevents these three clients from adding a
  duplicate fatal UTF-8 JSON-object decoder.

## Consequences

- The shared Sites HTTP boundary now owns both bounded response collection and
  the common object-decoding step, while provider policy stays with the
  provider clients.
- The helper uses JavaScript `JSON.parse`, which validates JSON syntax but
  does not reject duplicate object keys. This is an explicit limitation; do
  not claim cross-runtime duplicate-key parity from this ADR.
- The architecture check protects the selected call sites and source pattern;
  it does not prove every dynamic response path in the Worker.

## Revisit when

- A new provider response needs a different top-level shape or duplicate-key
  rejection; or
- changes to the byte reader alter cancellation, size, or error semantics.
