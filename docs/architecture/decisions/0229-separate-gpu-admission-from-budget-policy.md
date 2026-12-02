# 0229: Separate GPU workload admission from monetary budget policy

**Status:** accepted in source  
**Date:** 2026-12-03

## Context

The Sites capability read model loaded the D1 `modal_gpu_admission_policy`
workspace bit through `provider_budget_policy.js` and exposed it inside the
Modal `provider_budgets` item as `modal_gpu_admission_enabled`. The route could
still be disabled by its environment kill switch, provider adapter, profile,
or another gate. Thus a response could show `modal_gpu_admission_enabled: true`
next to `providers[].enabled: false`, while appearing to put execution
admission inside the budget object.

The same budget module also mixed monetary ceiling assessment with GPU
admission assessment. This made budget readiness and workload readiness harder
to reason about independently.

## Decision

- `provider_budget_policy.js` owns monetary ceilings, reservations, and the
  budget projection only.
- `modal_gpu_policy.js` owns both Modal GPU workload gates: the deployment
  environment kill switch and the D1 workspace admission bit. It returns their
  availability and enabled state separately, plus a combined fail-closed
  decision.
- Capabilities reports this state at
  `machine_state.modal_gpu_workload_admission`. Owner-selected training reports
  the combined `gpu_workload_admission_enabled` and availability independently
  from `budget_policy`.
- `providers[].enabled` and `owner_selected_training.ready_to_prepare` remain
  the route-level readiness signals. Neither budget readiness nor one
  admission bit alone implies that execution can proceed.
- The public `modal_gpu_admission_enabled` and
  `owner_selected_training.provider_budget_admission_enabled` values remain as
  compatibility aliases for the D1 workspace bit. Tool guidance labels them
  compatibility-only and directs clients to the explicit admission/readiness
  fields.
- The budget reservation's `INSERT ... SELECT` retains its D1 admission
  predicate within the atomic reservation and claim flow, preventing the gate
  from changing between a prior read and reservation.

## Consequences

Budget policy can be inspected when admission is disabled or unavailable.
Route-readiness responses distinguish the deployment switch, workspace gate,
budget, and adapter/profile blockers. There is no change to cost ceilings,
reservation amounts, D1 schema, provider credentials, or provider execution.

## Verification

Worker tests cover both gates, missing/malformed D1 policy, budget projection
independence, compatibility fields, route readiness, and exact submit blocking.
The architecture guard prevents the budget projection from re-reading or
reintroducing the admission field. Full Sites tests pass at the source head;
this does not establish a production release.
