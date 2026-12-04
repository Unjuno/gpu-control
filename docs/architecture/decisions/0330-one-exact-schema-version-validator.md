# ADR 0330: One exact schema-version validator

- **Status:** Accepted
- **Date:** 2026-12-04
- **Decision owners:** GPU Control maintainers

## Context

Versioned control-plane objects validate schema versions at multiple boundaries:
direct dataclass validation, persisted JSON loading, configuration policy checks,
provider evidence, and authenticated workload results. Python considers
`True == 1`, so a direct `schema_version != 1` check accepts a boolean. Several
contracts separately implemented the correct exact-integer check, allowing
the same rule to drift.

## Decision

`gpu_control.object_contracts.require_schema_version()` owns the structural
rule: a schema version must have exact type `int` and equal the expected
version. Callers supply their domain exception type and may preserve a
contract-specific wrong-type message. Domain modules continue to own which
version is expected and the rest of each schema's semantic validation.

All versioned Python core and Gateway control-plane, provider-evidence, policy,
completion, and workload-result boundaries use this helper. This includes the
Gateway's signed authorization envelopes, candidate receipts, provider
observations, local smoke results, and persisted plan projections. The helper
does not coerce values, change serialized fields, or merge distinct schemas.

## Consequences

- Boolean versions are rejected by both object and deserialization paths.
- Error types and established messages remain domain-owned.
- Static architecture tests keep the shared validator as the sole version
  predicate for the covered contracts.
- JavaScript Worker and external provider schemas remain governed by their own
  runtime contracts; this ADR does not claim cross-language implementation
  unification.

## Validation

The root and focused Gateway Python test suites and architecture graph guards
pass. No provider, credential, budget, deployment, or experiment state was
changed.
