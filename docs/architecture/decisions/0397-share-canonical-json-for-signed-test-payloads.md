# ADR 0397: Share canonical JSON encoding in signed-payload tests

## Status

Superseded by [ADR 0402](0402-centralize-canonical-json-bytes.md)

## Context

Four Gateway test modules carried identical JSON serialization helpers to sign
provider receipts and paid/credit authorization envelopes. Production signing
uses `gpu_control.canonical_json`; duplicated fixture encoders could drift from
that owner and from each other.

## Decision

At the time, `canonical_payload_test_support.canonical_payload_bytes` adapted
the production `canonical_json` result to ASCII bytes required by test signing
calls. This test-only boundary was later generalized into the production
canonical-byte helper in ADR 0402, and the adapter was removed.

## Consequences

- Signed fixture bytes followed the same canonical JSON owner as production.
- Signature payloads and runtime contracts remain unchanged.
- The historical test-only adapter is no longer present.
