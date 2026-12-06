# ADR 0072: Derive the public status schema from the result owner

- **Status:** implemented in the Sites Worker.
- **Date:** 2026-11-30
- **Scope:** MCP result status values and the advertised output JSON Schema.

## Context

After local normalization and adapter validation shared one envelope owner,
the four accepted status values still appeared once in the validator and again
in the MCP tool output schema. This allowed advertised client validation to
drift from runtime acceptance.

## Decision

1. `mcp_result_envelope.js` owns the immutable `MCP_RESULT_STATUSES` list.
2. Both the runtime validator and `OUTPUT_SCHEMA` derive their accepted status
   values from that list.
3. A contract test checks that the published output schema uses the owner list.

## Consequences

- Adding or removing an envelope status has one source of truth for runtime
  validation and advertised MCP output contracts.
- The schema continues to permit provider-specific fields while preserving the
  shared outer status contract.

## Evidence and limits

- The MCP contract test asserts the schema/owner identity; the complete Sites
  suite and Worker architecture graph are run for the change.
- The enum remains a Worker-side authority; cross-runtime Python parity stays
  under A10.
