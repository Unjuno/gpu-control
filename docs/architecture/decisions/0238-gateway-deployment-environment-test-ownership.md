# ADR 0238: Give deployment environment template tests a focused owner

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Gateway test organization

## Context

`test_configuration_ownership.py` mixed the `Settings` parsing and validation
contracts with deployment template inventory, placeholder redaction, and
secret-value rejection. Deployment examples are a separate operator-facing
contract: they must match the runtime-owned setting inventory while never
containing live secret values.

## Decision

Move the deployment template inventory, parser, secret placeholder rules, and
deployment-only assertions to `test_deployment_environment_ownership.py`.
Keep `test_configuration_ownership.py` focused on Gateway Settings ownership.
Move the shared Settings environment-name AST query into the existing test
support module so the deployment inventory and Settings ownership tests do not
duplicate the query.
Add the new module to the Gateway API contract manifest and architecture map;
retain the complete suite assignment guard.

## Consequences

Contributors can run deployment-template checks independently from Settings
parser checks. The template contract remains test-owned and validates the
existing deployment files against runtime owners; this split does not claim
to inspect hosted environment values or grants. Runtime behavior is unchanged.

## Verification

The focused configuration and deployment-template suites pass, the Gateway
API contract manifest assigns each module exactly once, and the full
manifest-driven suite passes.
