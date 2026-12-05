# ADR 0070: Validate delegated experiment success envelopes

- **Status:** implemented in the Sites Worker adapter client.
- **Date:** 2026-11-30
- **Scope:** HTTP 2xx responses for delegated `experiment_*` tools.

## Context

`provider_adapter_client.js` bounded the response body and required a JSON
object, but returned any object from an HTTP 2xx response. The public MCP result
normalizer intentionally accepts convenient local domain values and converts
unknown objects into an `ok` envelope. Together, those behaviors could turn a
malformed remote adapter response into an apparent successful tool result.

## Decision

1. Before returning an authenticated adapter's `experiment_*` 2xx response, validate the
   shared versioned result envelope: schema version 2, a known status,
   `human_summary`, object-valued `machine_state`, string-valued action list,
   and nullable-string `blocking_reason`.
2. Reject an invalid envelope with the existing stable
   `GATEWAY_DELEGATION_INVALID_RESPONSE` transport error.
3. Keep provider-specific fields inside `machine_state`; do not constrain or
   reinterpret their domain semantics at the transport boundary.
4. Keep non-2xx error parsing and the public MCP result normalizer unchanged.
   RunPod relay receipts and training provider-state responses retain their
   distinct contracts and remain validated by their domain owners.

## Consequences

- A malformed delegated experiment success cannot be silently normalized into
  a successful MCP result.
- Provider adapters retain their domain-specific state while sharing one
  required outer shape.
- The validator remains at the remote trust boundary; local domain results
  keep their existing normalization behavior.

## Evidence and limits

- Focused tests cover malformed 2xx responses and provider-specific state.
- This change does not validate the semantic contents of `machine_state` or
  prove the deployed adapter currently returns this shape.
