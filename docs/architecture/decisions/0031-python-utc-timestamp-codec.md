# ADR 0031: Give Python UTC timestamp syntax one owner

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** reusable Python control-plane and Gateway timestamps, including
  RunPod evidence.

## Context

Execution, pricing, authorization, lifecycle, result, provider-finalization,
controller, selection, RunPod and Gateway modules each parsed or formatted
timestamps. Most values are UTC evidence, while Docker's RFC3339 timestamps are
converted to epoch seconds and may carry an explicit offset. Implementations
were similar but differed in whitespace acceptance and public errors. Those
differences belong to domain boundaries; duplicating the underlying ISO
parser and UTC codec does not.

## Decision

- `gpu_control.utc_timestamp` owns ISO 8601 parsing, UTC `datetime`
  validation/normalization, and canonical `Z` formatting. Its generic ISO
  parser preserves offsets for epoch conversion; the UTC parser composes it
  with strict zero-offset validation.
- The parser's whitespace policy is explicit. Lifecycle, results and pricing
  may strip surrounding whitespace where their existing contracts did so;
  execution, authorization, provider captures and RunPod callers retain their
  established strictness.
- Domain modules keep their public exception types, messages, field validation,
  and error precedence by translating the low-level codec error at their
  boundary. `providers.runpod_time` remains the adapter for RunPod's
  provider-specific error text and whitespace parameters.
- `selection.py` and Gateway timestamp producers use the shared formatter for
  quota evidence, signed envelopes, and provider observations. Gateway's local
  Docker timestamp conversion uses the generic ISO parser.
- An architecture test confines direct `datetime.fromisoformat`, UTC offset
  validation, and `isoformat().replace(..., "Z")` use across Python core and
  Gateway runtime modules to this codec.

## Consequences

- Python control-plane modules cannot drift in timezone acceptance or UTC
  serialization while retaining their distinct input and error contracts.
- The generic codec depends only on the standard library. Provider errors and
  business validation stay in their owning modules.
- The static guard covers direct syntax in tracked Python core and Gateway
  runtime modules; it does not analyze dynamic calls or third-party timestamp
  implementations.
- `providers/runpod_time` is no longer a second low-level codec owner. Its
  remaining purpose is the RunPod-specific error and input-policy boundary.

## Revisit when

- A contract adopts a non-ISO timestamp wire format or non-UTC semantics; or
- timestamp error normalization can move to a shared public domain contract
  without breaking established caller behavior.
