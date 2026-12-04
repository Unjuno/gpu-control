# ADR 0071: Give the MCP result envelope one owner

- **Status:** implemented in the Sites Worker.
- **Date:** 2026-11-30
- **Scope:** local domain-result normalization and delegated experiment replies.

## Context

The Worker normalized local tool values in `mcp_tool_result.js` and separately
repeated the required envelope checks in `provider_adapter_client.js`. Both
implemented the same version, status, summary, and machine-state rules, while
the adapter boundary also checked the complete action and blocker fields. A
change to the public envelope could therefore drift between local and remote
paths.

## Decision

1. `mcp_result_envelope.js` owns envelope validation and local normalization.
2. Local normalization may accept missing action/blocker defaults and fills
   them in; remote delegated `experiment_*` responses must satisfy the full
   envelope before being returned.
3. Provider-specific adapter output remains opaque inside `machine_state`.
   RunPod relay and training provider-state routes retain their separate
   result contracts.
4. Non-object domain values, including arrays, are wrapped under `value` so
   the public `machine_state` remains an object as required by the schema.

## Consequences

- Local and delegated experiment paths share one status/type rule.
- The exact-write boundary still rejects incomplete remote success envelopes.
- The pure envelope module does not depend on MCP transport versions or HTTP.

## Evidence and limits

- Focused normalization and adapter tests cover defaulted local envelopes,
  strict delegated envelopes, malformed values, and provider-state retention.
- This is the Worker-side authority only; Python adapter envelope production
  and cross-runtime fixture parity remain A10 work.
