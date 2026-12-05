# ADR 0397: Share canonical JSON encoding in signed-payload tests

## Status

Accepted

## Context

Four Gateway test modules carried identical JSON serialization helpers to sign
provider receipts and paid/credit authorization envelopes. Production signing
uses `gpu_control.canonical_json`; duplicated fixture encoders could drift from
that owner and from each other.

## Decision

`canonical_payload_test_support.canonical_payload_bytes` adapts the production
`canonical_json` result to ASCII bytes required by test signing calls. All four
fixtures use it. The Gateway test-structure contract verifies equivalence and
rejects a local `_canonical` implementation in those consumers.

## Consequences

- Signed fixture bytes follow the same canonical JSON owner as production.
- Signature payloads and runtime contracts remain unchanged.
- Test-only byte encoding stays isolated from application modules.
