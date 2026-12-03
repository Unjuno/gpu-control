# ADR 0128: use the core encoder for Gateway cursors

## Status

Accepted for A248.

## Context

Experiment-list cursors are URL-safe Base64 wrappers around a compact JSON
object containing the owner, creation timestamp, and run ID. `_cursor_encode`
maintained a local sorted-key serializer with the same byte format already
defined by `gpu_control.canonical_json`.

## Decision

Keep cursor fields, owner binding, Base64 URL-safe encoding, padding removal,
and decode validation in `experiment_api.py`. Use the core canonical JSON
encoder for the cursor payload bytes. A literal encoded-cursor vector and an
AST ownership check protect the existing public cursor format.

## Consequences

- Cursor generation uses the same canonical JSON authority as persisted
  fingerprints and signed evidence.
- Existing cursors remain byte-compatible; no cursor schema or lifetime changes.
- Decoding remains local because it owns cursor-specific validation and error
  behavior.
