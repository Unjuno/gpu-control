# ADR 0420: isolate Gateway public run integrity projection

**Status:** Accepted  
**Date:** 2026-12-06

## Context

`ExperimentService` owns owner-scoped queries and experiment orchestration, but
also redacted database fields and revalidated signed candidate GPU results on
every public run read. Candidate-result validation depends on canonical plan
and result contracts, trusted receipt keys, and the service clock. Keeping that
trust boundary embedded in the orchestration module made the service a second
owner of result-disclosure policy and obscured the rule that a stored success
must be reverified before it reaches the caller.

## Decision

`run_public_view.py` owns the public run field allowlist and persisted candidate
result integrity verification. It returns a fail-closed public failure
projection when plan, result, binding, GPU evidence, or receipt validation
fails. `ExperimentService` remains responsible for owner authorization,
queries, and lifecycle orchestration, and calls the projection after reading a
run. The projection receives current settings and clock dependencies from the
service so trusted keys and time retain their existing source and semantics.

## Consequences

- Candidate-result disclosure policy has one cohesive owner and a narrow
  service-facing function.
- Existing public fields, integrity checks, error response, and owner boundary
  remain unchanged.
- The projection is Gateway-owned; it does not replace Sites or Modal provider
  observation contracts.
- Integration tests continue to verify the behavior through `ExperimentService`,
  while an architecture test guards the module boundary.
