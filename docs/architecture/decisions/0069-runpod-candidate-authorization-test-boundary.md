# ADR 0069: Isolate RunPod candidate authorization test ownership

- **Status:** implemented in the Gateway test suite; runtime behavior unchanged.
- **Date:** 2026-11-30
- **Scope:** Gateway experiment API worker contracts for RunPod candidates.

## Context

`test_experiment_api_provider_cleanup.py` grouped free-candidate result and
cleanup behavior with worker tests for RunPod account leases, persisted
challenge recovery, and paid authorization. Those RunPod cases exercise a
separate provider-submission security boundary and should be runnable as one
focused contract.

## Decision

1. `test_experiment_api_runpod_authorization.py` owns the RunPod candidate
   worker cases for HMAC-scoped account leases, persisted challenge recovery,
   and fail-closed behavior when signed paid authorization is unavailable.
2. `test_experiment_api_provider_cleanup.py` retains free-candidate result and
   cleanup contracts plus lease cleanup/recovery at the provider-cleanup
   boundary.
3. Preserve both moved test function ASTs exactly; do not create a shared test
   engine or move their behavior into production code.
4. Gateway API contract CI must select both test modules explicitly.

## Consequences

- Contributors can run the RunPod candidate authorization slice independently
  from the free-provider result/cleanup path.
- Provider-account lease storage and cleanup helpers remain owned by their
  existing domain test support; this split adds no parallel fixture owner.
- Coverage and runtime semantics are unchanged.

## Evidence and limits

- Tests: `gateway/tests/test_experiment_api_runpod_authorization.py` and
  `gateway/tests/test_experiment_api_provider_cleanup.py`.
- CI selection: `.github/workflows/gateway-ci.yml`.
- The moved test ASTs compare exactly to their pre-split versions. The focused
  three-module selection passes 8 tests locally; exact-head CI remains pending
  for the pushed candidate.
