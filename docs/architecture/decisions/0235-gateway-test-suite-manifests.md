# ADR 0235: Make Gateway CI test-suite membership explicit

## Status

Accepted

## Context

Gateway CI selected test modules directly in `.github/workflows/gateway-ci.yml`.
The growing lists were difficult to audit against `gateway/tests/test_*.py`:
new contracts could remain outside routine CI without any failure, while
infrastructure-dependent tests had no central inventory explaining their
exclusion.

## Decision

Keep the existing three runtime boundaries—provider-runtime, in-process API
contracts, and PostgreSQL contracts—but make their membership authoritative in
`gateway/tests/ci/*.txt`. List tests that require disposable infrastructure or
explicit smoke configuration in `opt-in.txt`, with a reason on each line.
`test_test_module_contracts.py` enforces that all Gateway test modules are
present exactly once in one routine suite or have one documented opt-in entry,
and that the workflow expands every routine manifest directly into its pytest
command.

This is test organization, not a change to product/runtime module ownership.
Tests that stop or restart infrastructure remain outside routine CI until the
required disposable environment is provisioned explicitly.

## Consequences

- Adding a Gateway test requires assigning it to one routine suite or adding a
  concrete opt-in reason; omissions become a failing architecture test.
- CI suite membership can be audited and edited without changing workflow
  command structure.
- Suite boundaries remain visible in the workflow and are not collapsed into a
  single undifferentiated test job.
- The manifests and structural guard must be changed together when a module is
  added, renamed, or intentionally reclassified.
