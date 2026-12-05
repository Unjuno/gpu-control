# ADR 0461: Isolate experiment provider prepare strategies

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment preparation maintainers

## Context

`prepare_experiment` combined the common request/authentication and
idempotency path with two provider routes that have different safety policies:
candidate-bound GPU admission based on signed provider evidence, and
operator-authorized local CPU admission based on local policy, worker
registration, and artifact-storage readiness. Keeping both policy sets inline
made changes to either route harder to review independently.

## Decision

Keep input validation, owner authorization, idempotent replay, workload/source
identity checks, and provider-route dispatch in `experiment_prepare.py`. Move
GPU-specific evidence selection, immutable-image validation, plan creation, and
approval response into `experiment_gpu_prepare.py`. Move local CPU policy,
backend, artifact-storage gates, plan creation, and response into
`experiment_local_cpu_prepare.py`.

Both route owners retain the existing `ExperimentService` admission and
persistence entry points. Public tool schemas, response fields, error/blocker
vocabulary, and execution behavior remain unchanged. An architecture contract
guards the route ownership boundary; existing integration tests cover both
routes and their admission failures.

## Consequences

- GPU and local CPU policies can be reviewed and changed independently.
- The shared prepare entry point is a compact dispatcher over common gates.
- A new provider-specific policy belongs in its own strategy owner rather than
  growing the common orchestrator.
