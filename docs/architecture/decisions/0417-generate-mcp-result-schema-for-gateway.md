# ADR 0417: Generate the MCP result schema for the retained Gateway

## Status

Accepted

## Context

The versioned MCP result envelope is defined in
`sites/gpu-control-sites/modal/contracts/mcp-result-envelope.json` and
generated for the Sites Worker and Modal adapter. The retained Python Gateway
also advertises the same `experiment_*` output contract, but `protocol.py`
contained a hand-maintained copy of its schema. A future field or status change
could update the canonical contract and Sites while silently leaving Gateway
advertising stale data.

The Gateway remains a separate local-compatibility service. Sharing this
contract does not make it a production dependency or combine its provider,
storage, or lifecycle implementations with Sites.

## Decision

Generate a Gateway Python contract module from the existing canonical JSON
source. `gateway.gpu_gateway.protocol` imports that generated output schema
instead of constructing a second literal. The generator's check mode and the
Gateway tool-surface test verify freshness and use of the generated value.

Keep the existing schema version, required fields, and extension allowances
unchanged. Tightening the envelope or provider-specific `machine_state` shape
requires a separate compatibility review and versioned contract decision.

## Consequences

- One JSON file owns the public MCP result-envelope schema for Worker, Modal,
  and Gateway.
- The Gateway copy is generated output and must not be edited directly.
- Runtime response data, transport behavior, and provider ownership do not
  change.
- `machine_state` and top-level extension fields remain open under schema v2;
  the contract does not claim unknown fields are rejected everywhere.
