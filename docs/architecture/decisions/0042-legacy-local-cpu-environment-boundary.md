# ADR 0042: Keep the legacy local CPU workload environment explicit

**Status:** Accepted
**Date:** 2026-11-30

## Context

The legacy Gateway's local CPU container is a separate execution boundary from
the Sites Worker and Modal workloads. Its backend selects a small run-specific
environment, and a deadline supervisor launches the smoke program. Without
tests at both process edges, a newly added ambient value could be forwarded
without an explicit contract decision.

## Decision

The backend and supervisor share one exact five-key run contract:

- `GPU_CONTROL_RUN_ID`
- `GPU_CONTROL_SOURCE_SHA`
- `GPU_CONTROL_PLAN_FINGERPRINT`
- `GPU_CONTROL_RUNTIME_SECONDS`
- `GPU_CONTROL_PARAMETERS_JSON`

`gateway/tests/test_local_backend.py` checks the container-creation projection
and verifies that the supervisor forwards only those keys, excluding ambient
credentials such as `GITHUB_TOKEN` and `DATABASE_URL`. The separate
`GATEWAY_LOCAL_CPU_POLICY_FILE` setting remains owned by `admission.py` under
its existing AST contract.

## Consequences

- Run-specific values are not confused with deployment settings or ambient
  host configuration.
- Adding a workload value requires updating the producer, supervisor,
  consumer, and exact-key contract together.
- This records source-level behavior; it does not imply that the legacy
  Gateway service is deployed or enabled.
