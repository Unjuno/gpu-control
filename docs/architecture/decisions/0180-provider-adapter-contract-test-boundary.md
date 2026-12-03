# ADR 0180: Separate provider-adapter conformance tests from lifecycle tests

## Status

Accepted

## Context

The Modal provider-adapter core test module mixed cross-runtime contract
conformance (shared schemas, artifacts, lifecycle vocabulary, and result
envelopes) with provider submission and lifecycle behavior. Contributors could
not run those independent responsibilities separately, and the test double
was embedded in the behavior file despite being needed by contract cases.

## Decision

Move the shared contract cases into `test_provider_adapter_contracts.py` and
put the common fake backend in `_provider_adapter_test_support.py`. Keep
provider behavior cases in `test_provider_adapter_core.py`, and include both
modules in the existing Gateway CI invocation.

## Consequences

- Cross-runtime conformance and provider lifecycle can be reviewed and run
  independently.
- Both suites remain covered by the same CI job and dependency environment.
- The fake backend remains a test-only helper, with no runtime abstraction.

## Validation

Run both focused modules and the full Gateway provider/Gateway contract CI
invocation.
