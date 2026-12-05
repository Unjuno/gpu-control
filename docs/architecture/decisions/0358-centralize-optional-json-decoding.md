# ADR 0358: Centralize optional JSON text decoding

## Status

Accepted

## Context

`safeJson` lived in `experiment_input_contract.js` even though it was a generic
persisted-text decoder. It used native `JSON.parse`, while the Worker JSON
codec already rejects malformed syntax and duplicate decoded object keys.
Registered artifact discovery and experiment listing used the helper for
owner-bound persisted records.

## Decision

`json_codec.js` owns `parseJsonTextOrNull`: it accepts only text, uses the
canonical duplicate-key-rejecting parser, and returns `null` for non-text,
malformed, or ambiguous input. Migrate the registered prepare and experiment
list readers to this API. Keep each caller's fallback behavior and domain
validation local.

## Consequences

- Optional persisted JSON reads have one parser and one duplicate-key policy.
- Invalid and ambiguous records continue to be skipped or projected as absent.
- The generic parser no longer depends on tool-input validation.
- Other readers with distinct throwing/error-mapping behavior are not changed
  by this batch.
