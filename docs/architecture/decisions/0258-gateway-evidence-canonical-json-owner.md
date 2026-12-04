# ADR 0258: use the core canonical JSON encoder for Gateway evidence

## Status

Accepted for A241.

## Context

Gateway candidate receipts and signed provider observations each encoded JSON
with the same sorted-key, compact, ASCII-safe, finite-number rules. Gateway
signed authorization already used `gpu_control.canonical_json.canonical_json`
for that exact encoding behavior. Separate implementations could drift on
Unicode, non-finite numbers, or formatting while producing security-sensitive
digests and signatures.

## Decision

The core `gpu_control.canonical_json.canonical_json` function owns the byte
representation policy. `candidate_receipts._canonical()` and
`provider_evidence._canonical()` delegate JSON string encoding to it, then
retain their own ASCII conversion, size bounds, and domain-specific error
types. The canonical JSON contract test enforces these imports and calls.

## Consequences

- Signed receipts and provider observations use the same JSON serialization
  rules as Gateway authorization and the Python control package.
- Receipt and observation size limits and public error messages remain owned by
  their respective domain modules.
- Their verification and signing tests continue to build independent fixture
  bytes, so they still detect a changed production encoding.
- This changes source ownership only; it does not alter provider behavior or
  establish runtime/deployment availability.
