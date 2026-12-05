# ADR 0366: Strictly decode operator JSON configuration

## Status

Accepted

## Context

The operator-owned workload registry and local CPU admission policy used
`json.loads` directly. Duplicate keys silently collapsed and non-finite values
could enter parsed configuration, even though request and provider JSON already
uses the shared strict decoder.

## Decision

Decode the workload registry and local CPU policy with
`gpu_control.json_object.load_json_object`. Keep source selection, environment
ownership, file access, schema validation, admission semantics, and fail-closed
behavior in their existing modules. Add both consumers to the architecture
contract.

## Consequences

- Duplicate keys, non-standard constants, and non-finite numbers are rejected
  consistently at configuration load time.
- These files remain operator-selected; no MCP caller gains path or config
  control.
- Existing inline-over-file precedence and the demo fallback remain unchanged.
