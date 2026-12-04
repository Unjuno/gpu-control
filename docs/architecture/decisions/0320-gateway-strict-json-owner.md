# ADR 0320: Route Gateway JSON decoding through the core strict decoder

## Status

Accepted

## Context

The core `gpu_control.json_object` module already owned duplicate-key rejection
for persisted control-plane contracts and provider APIs. Gateway request bodies,
OIDC responses, and local-worker output repeated duplicate-key hooks. Those
copies differed in their handling of non-standard `NaN`/`Infinity` constants
and exponent overflow, and ordinary Docker metadata reads bypassed the shared
decoder entirely.

## Decision

`gpu_control.json_object` is the syntax owner for control-plane JSON. It rejects
duplicate object keys and non-finite floating-point values, including overflow
such as `1e999`, while retaining the parsed value shape and reporting the path
of a non-finite field. Gateway boundaries use this decoder and translate its
typed errors into their existing domain messages. Request/response byte limits,
OAuth stream bounds, schema validation, and provider error ownership remain at
their existing boundaries. The architecture test includes the Gateway modules
to prevent local `json.loads` decoders from returning.

## Consequences

Gateway input handling shares the established syntax owner. Invalid numeric
JSON is rejected consistently, while field-aware RunPod errors, OAuth error
classification, Gateway invalid-JSON responses, and local-output limits remain
available to callers.
