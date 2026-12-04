# ADR 0117: Gateway readiness policy owner

- **Status:** Accepted
- **Date:** 2026-12-01
- **Scope:** Gateway `/readyz` policy and response projection

## Decision

`gpu_gateway.readiness.gateway_readiness_response` owns the readiness policy:
database migration and heartbeat reads, provider/workload graph validation,
enabled-workload evaluation, local CPU artifact-storage and admission checks,
authentication readiness, and the stable response shape. The HTTP route in
`gpu_gateway.app` delegates to this owner.

Readiness remains read-only. It does not run migrations, start compute, or
change provider state. Existing response fields, status codes, freshness
boundaries, and local CPU requirements remain the contract. Database access
continues to fail closed while authentication errors keep their existing
false result.

## Rationale

The route previously mixed HTTP composition with storage, lifecycle health,
registry policy, local CPU admission, and artifact checks. Keeping those
concerns in one policy module makes the route shallow and gives readiness
behavior a single owner and focused test seam.

## Consequences

- `app.py` delegates readiness evaluation to one function.
- `readiness.py` imports the concrete policy dependencies it coordinates.
- Tests patch dependencies at the policy owner and guard route delegation.
- No compatibility facade is retained because the former route-local logic
  had no external import contract.
- The response remains an HTTP `JSONResponse`; introducing a second internal
  response model would add a translation layer without simplifying callers.

## Verification

Full Gateway tests, readiness and ownership tests, Python compilation, package
boundary acyclicity and dependency-direction checks, and `git diff --check`
pass at source `035103ceaf582e22859551d81a451a56587ddeb6`. Exact-head GitHub
checks pass: CI `46494577484`, Project bridge `46494577341`, and Gateway
contracts `46494577561`. This is source validation, not a deployment or
provider-execution claim.
