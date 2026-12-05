# ADR 0459: Give selected-plan admission a validation owner

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment preparation maintainers

## Context

`ExperimentService` owned validation for two distinct selected-plan routes:
candidate-bound GPU plans and operator-preauthorized local CPU plans. The GPU
path checks workload identity, schema, cost/runtime bounds, current signed
provider evidence, and private artifact ownership for ZeroGPU. The local path
rechecks registered workload identity, schema, and the operator's admission
decision. Both delegate row creation to the shared idempotent persistence
owner, but their validation policies are not the same contract.

## Decision

`experiment_plan_admission.py` owns the selected-plan admission checks and
payload construction for both GPU and local CPU routes. It exposes
`prepare_bound_gpu_plan` and `prepare_local_plan`; the stable
`ExperimentService.prepare_bound_gpu` and `prepare_local` methods delegate to
them. The service remains the owner of atomic idempotency, capacity, and run
row persistence through `_persist_prepared_run`.

An architecture contract requires those service methods to delegate to the
plan-admission owner and that the shared persistence transaction remain in the
service. Provider evidence and owner artifact tests continue to exercise the
stable service entry points.

## Consequences

- Each selected-plan policy and its source/artifact evidence are reviewed in a
  focused module.
- Shared idempotency, open-run capacity, transaction locking, and persistence
  still have one owner.
- `ExperimentService` is smaller without changing its callers or execution
  policy.
