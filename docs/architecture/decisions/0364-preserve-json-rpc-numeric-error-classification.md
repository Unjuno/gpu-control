# ADR 0364: Preserve JSON-RPC error classification for non-finite numbers

## Status

Accepted

## Context

The shared JSON decoder rejects exponent overflow such as `1e999`. Before the
Gateway HTTP decoder used it, that input was syntactically parsed and then
rejected by JSON-RPC request validation as `-32600 Invalid Request`. JSON's
non-standard constants (`NaN`, `Infinity`) were parse errors (`-32700`). Mapping
every shared decoder failure to a JSON-RPC parse error (`-32700`) would change
the existing wire contract.

## Decision

Keep rejection in `gpu_control.json_object`, distinguishing non-standard
constants (`non_standard_constant`) from syntactically valid numeric overflow
(`non_finite_number`). Map numeric overflow to an invalid JSON-RPC request;
non-standard constants, syntax, UTF-8, and duplicate-key failures remain parse
errors.

## Consequences

- Non-standard constants and non-finite numbers cannot enter Gateway request
  processing.
- Existing JSON-RPC error categories remain stable.
- RunPod result errors retain the specific field path for both rejected
  non-standard constants and numeric overflow.
- The shared decoder remains the sole Python implementation of JSON number
  finiteness and duplicate-key rules.
