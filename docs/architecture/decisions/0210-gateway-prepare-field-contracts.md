# ADR 0210: Share Gateway prepare field constraints

Status: accepted

## Context

The service-level and ChatGPT-facing prepare models independently declared the
same maximum-cost string language and idempotency-key pattern and bounds. The
models have distinct responsibilities and defaults, but these field
constraints should not drift between them.

## Decision

`gpu_gateway.experiment_input_fields` owns the shared maximum-cost pattern and
idempotency-key pattern and length bounds. Both models consume these
constraints while retaining their own defaults and all other fields.

## Consequences

- Both prepare schemas advertise the same accepted language and key bounds.
- The service and MCP-facing models remain separate contracts.
- Tests verify schema parity and representative accepted/rejected values.
- Existing accepted values and defaults remain unchanged.
