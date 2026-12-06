# ADR 0332: Reject duplicate object keys in Sites JSON

- **Status:** accepted and implemented in source.
- **Date:** 2026-12-04
- **Scope:** JSON text and byte decoding through `worker/json_codec.js`.

## Context

The Sites JSON codec delegated directly to JavaScript `JSON.parse`, which
silently keeps the last value for duplicate object keys. Python control-plane
decoders already reject duplicates. An MCP request such as one with two
different `method` or `id` members could therefore have ambiguous meaning
across client, Gateway, and Sites boundaries.

ADR 0033 intentionally left duplicate-key rejection out until a caller needed
it and a parser could be verified. The MCP HTTP request boundary is that
caller; provider and GitHub JSON also benefit from the same unambiguous syntax
rule.

## Decision

- `json_codec.js` scans JSON structure before native parsing and rejects a
  repeated decoded key within the same object. Escaped spellings of the same
  key are duplicates; identical keys in separate nested objects are valid.
- Native `JSON.parse` remains the authority for full JSON grammar and the
  returned JavaScript value. The scan adds only duplicate-key rejection.
- Bounded body acquisition, UTF-8 handling, schema/shape validation, and
  caller-specific error mapping remain at their existing owners.
- Request parse errors continue to become the existing JSON-RPC parse error;
  response consumers continue to map malformed JSON through their existing
  stable domain error.

## Consequences

- Sites, Gateway, and Python control-plane JSON decoders reject ambiguous
  duplicate object members instead of silently choosing a value.
- Valid JSON values and serialized wire formats do not change. Inputs with
  duplicate keys, which were previously accepted with last-value semantics,
  are now rejected.
- The scanner is covered for nested objects, arrays, escaped equivalent keys,
  separate object scopes, and malformed syntax; no domain-specific object
  shape or byte limit is moved into the codec.

## Revisit when

- A supported external contract explicitly requires duplicate-key acceptance;
  or
- a reviewed parser change can preserve ambiguity rejection with lower
  complexity and equivalent test coverage.
