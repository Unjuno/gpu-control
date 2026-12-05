# ADR 0360: Give Worker JSON text one parser

## Status

Accepted

## Context

Even after optional persisted reads moved to `parseJsonTextOrNull`, Worker
modules still called native `JSON.parse` directly for plans, results, receipts,
execution specs, OAuth state, and other stored JSON text. Those paths differed
on duplicate-key handling despite sharing the same JSON syntax boundary.

## Decision

`worker/json_codec.js` is the only Worker runtime owner allowed to call native
`JSON.parse`. Consumers use `parseJsonText` when syntax errors should flow to
their existing local error handling, and `parseJsonTextOrNull` when invalid,
ambiguous, or absent input should map to `null`. The Worker architecture check
enforces that no other runtime module calls native `JSON.parse`.

## Consequences

- Every Worker JSON text parse rejects duplicate decoded keys consistently.
- Existing caller-specific exception mapping and output-shape validation stay
  unchanged.
- `json_codec.js` remains self-contained; `JSON.parse` inside that codec is
  its implementation detail, not a second runtime parser.
