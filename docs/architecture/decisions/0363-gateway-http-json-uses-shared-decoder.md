# ADR 0363: Use the shared JSON decoder for Gateway HTTP bodies

## Status

Accepted

## Context

`RequestBodyReader` already bounded request bytes and rejected duplicate keys
and named non-standard constants, but maintained a local JSON decoder. It did
not reject syntactically valid exponent values that decode to infinity, such as
`1e999`. The shared `gpu_control.json_object` decoder owns strict JSON syntax,
UTF-8, duplicate-key, and finite-number rules.

## Decision

Decode HTTP request bytes using `load_json_value`. Keep content-type checks,
stream bounds, form parsing, and the public `invalid_json` Gateway error at
`RequestBodyReader`. Include `http_inputs.py` in the architecture consumer
contract.

## Consequences

- All Python control-plane JSON decoding uses the same ambiguous-key and
  non-finite-number policy.
- Existing HTTP status, error code, message, and body-size limit stay stable.
- Top-level JSON shape validation remains with each request contract.
