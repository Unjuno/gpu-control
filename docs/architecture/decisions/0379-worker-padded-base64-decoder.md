# ADR 0379: Give padded standard Base64 decoding one Worker owner

## Status

Accepted

## Context

The Worker independently validated and decoded padded standard Base64 in PEM
parsing, RunPod account keys and completion markers, RunPod secret encryption,
GitHub training source files, and provider-adapter authentication. The provider
adapter's permissive text check diverged from its Python peer, which uses
validated standard Base64 decoding.

## Decision

`worker/base64.js` owns exact-value padded standard Base64 validation and byte
decoding. Callers retain encoded and decoded size bounds, key-length rules,
whitespace normalization that belongs to source-file or PEM parsing, and their
stable domain errors. URL-safe unpadded Base64 remains owned separately by
`worker/base64url.js`.

## Consequences

- Worker standard Base64 consumers share one alphabet, padding, and exact-end
  rule.
- Provider-adapter HMAC configuration now agrees with Python's strict decoder.
- Malformed text maps to the same existing boundary errors; resource bounds
  remain local to each caller.
