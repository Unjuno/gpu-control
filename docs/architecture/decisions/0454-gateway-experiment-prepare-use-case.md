# ADR 0454: Give Gateway experiment preparation a use-case owner

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment API maintainers

## Context

`experiment_api.invoke` combined tool dispatch, input validation, registration
lookup, immutable source checks, provider evidence selection, GPU plan
construction, local CPU admission, worker registration, artifact capacity,
and persistence. That placed a complete preparation use case in the public
tool dispatcher and made the dispatcher depend directly on those policies.
The response-state summary mapping also had one copy in that module.

## Decision

`experiment_prepare.prepare_experiment` owns the complete registered-workload
preparation flow. `experiment_api.invoke` remains the stable public dispatch
entry point and routes `experiment_prepare` to that use case. The input/output
contract module owns the public state summary vocabulary alongside its input
models and response envelope. The use case validates its own `PrepareInput`
and continues to call the existing policy, provider-selection, and service
owners; no policy or execution authority is duplicated.

An architecture contract requires the dispatcher to call the use case and
prevents registration/provider policy imports from returning to the dispatcher.

## Consequences

- The preparation decision path can be read and changed independently from
  status, submit, result, artifact, and list dispatch.
- Existing tool names, schemas, response fields, authorization checks,
  idempotency behavior, and provider execution boundaries remain unchanged.
- The module graph gains one owner module; this is intentional because the
  extracted module owns a full cohesive use case rather than forwarding calls.
- The split does not change the legacy Gateway's deployment status or enable
  any provider.
