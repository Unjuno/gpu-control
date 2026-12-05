# ADR 0224: Remove internal Worker forwarding exports

- **Status:** Accepted
- **Date:** 2026-12-03
- **Context:** Three Worker modules re-exported helpers or generated-contract
  values from their owning module. The exports were used only by local Worker
  callers or tests, not by an external package contract. They made imports
  appear to belong to the wrapper modules and retained compatibility without
  a real consumer requirement.

## Decision

- `training_input_contract.js` remains the owner of
  `normalizeTrainingArguments`; `index.js` and `modal_cpu_submission.js`
  import it directly, while `experiment_input_contract.js` owns fixed
  experiment input validation.
- `mcp_result_contract.js` remains the owner of the result schema version and
  status set; contract tests import those values directly.
- `mcp_result_envelope.js` remains the owner of envelope validation and
  normalization; its focused test imports the normalizer directly rather than
  through `mcp_tool_result.js`, which owns only MCP transport projection.
- Remove the three forwarding exports and guard the ownership/import boundary.

## Consequences

- Internal imports identify the module that owns each helper and contract.
- No external runtime behavior or MCP wire contract changes.
- No GitHub permission, migration, provider setting, deployment, or execution
  state changes.
