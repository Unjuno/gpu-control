# ADR 0236: Give Gateway workload registry contracts a focused test module

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Gateway test organization

## Context

`test_configuration_ownership.py` also contained contracts for workload model
and registry ownership, workload-registry environment access, registry-source
precedence, and OAuth scope identifiers. Those assertions protect separate
module owners and could not be run independently from the broader environment
and deployment configuration contract.

## Decision

Move those workload-registry and OAuth-scope assertions to
`test_workload_registry_ownership.py`. Keep the static process-environment
scanner in one test-support module and share it directly between both test
modules. Assign the new test module to Gateway API contract CI and retain all
assertions unchanged.

## Consequences

Contributors can run workload/registry/scope ownership contracts separately
from configuration parsing and deployment-template ownership. The test helper
has one implementation, while every Gateway test module remains assigned to
exactly one routine CI suite or a documented opt-in suite. This changes test
organization only; it does not change workload configuration, OAuth behavior,
or runtime environment access.

## Verification

The focused old/new modules pass together, and the Gateway CI manifest
structural contract confirms complete, disjoint module assignment.
