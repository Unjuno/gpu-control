# ADR 0462: Use one local CPU plan evaluation path

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway local CPU admission maintainers

## Context

The Gateway capability read model and local CPU prepare route each built a
registered-workload plan and evaluated the same operator admission policy.
They used the same inputs in the capability probe but duplicated the
plan-construction/evaluation sequence, allowing those paths to drift.

## Decision

`admission.evaluate_local_cpu_plan` owns construction and evaluation of one
local CPU plan at a single supplied timestamp. Capability reporting and
user-requested local CPU preparation both call it. Their surrounding concerns
remain separate: capabilities reports readiness without persisting, while
preparation binds request inputs and persists only after backend and artifact
gates. Worker submission keeps its distinct fresh revalidation contract.

## Consequences

- The same local plan rules and policy evaluation are applied in readiness and
  preparation.
- Capability reporting and request-specific validation retain their distinct
  responsibilities and responses.
- The repository map records the corrected A696 file-size entries alongside
  this snapshot.
