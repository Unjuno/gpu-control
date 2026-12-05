# ADR 0365: Strictly decode owner-bound experiment cursors

## Status

Accepted

## Context

Experiment list cursors are base64url-encoded canonical JSON, but decoding used
native `json.loads`. A caller could submit duplicate keys that collapsed into
one mapping before the exact field and owner checks. The cursor is an
untrusted, owner-bound pagination input and should use the same strict JSON
syntax owner as other control-plane inputs.

## Decision

Decode the base64url bytes with `gpu_control.json_object.load_json_object`,
retaining the existing encoded-size limit, exact field/type checks, owner
binding, and `invalid_cursor` response. Include `experiment_api.py` in the
architecture consumer contract.

## Consequences

- Duplicate keys, invalid UTF-8, non-standard constants, and non-finite values
  are rejected consistently.
- Cursor authorization and pagination semantics remain local to the experiment
  API.
- Malformed cursors retain the existing public error response.
