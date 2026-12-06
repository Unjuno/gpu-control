# ADR 0112: Separate Gateway capability and artifact-readiness test owners

**Status:** Accepted
**Date:** 2026-12-01

## Context

`gateway/tests/test_experiment_api_capabilities.py` covered both provider and
workload capability selection and the local CPU artifact-storage readiness
gate. The latter also covered control-store unavailability. Those are separate
failure domains with different setup and failure evidence, although both are
reported through the same public capabilities operation.

The Gateway API contract workflow explicitly lists its contract test files.
Moving these cases without updating that list would silently remove the
artifact-readiness cases from CI.

## Decision

Keep provider/workload selection and public capability projection tests in
`test_experiment_api_capabilities.py`. Move artifact capacity, minimum
headroom, capacity-probe failure, and control-store failure cases to
`test_experiment_api_artifact_readiness.py`. Add the new file to the same
Gateway API contract CI invocation.

Test bodies, assertions, fixtures, and production code remain unchanged. The
two files intentionally invoke the same public capability API; they are
separate because they establish independent readiness contracts.

## Consequences

- A developer can run the artifact-storage readiness contract without reading
  provider-selection fixtures.
- Changes to capability selection and artifact-storage readiness have clearer
  test ownership.
- The workflow's explicit list remains the authority for these contract
  suites; this change does not introduce test discovery or broaden CI scope.
- There is no runtime behavior, persisted-data, provider, credential, budget,
  admission, or deployment change.

## Validation

The full Gateway suite passed with 588 passed and 26 skipped. Exact-head CI
for source commit `9fac6c4e938baf252a3909f25f4e9e58148f152c` passed: Gateway
workflow run `46483799735`, Project bridge run `46483799734`, and CI run
`46483800213`.
