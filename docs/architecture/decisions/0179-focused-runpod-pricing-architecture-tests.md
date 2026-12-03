# ADR 0179: Give RunPod pricing architecture checks a focused test owner

## Status

Accepted

## Context

`test_runpod_architecture.py` mixed versioned provider-shape boundaries with
catalog pricing ownership. Pricing and inventory evidence already have
separate behavior-test modules, but their AST architecture checks were only
discoverable through the general provider architecture file.

## Decision

Move the five pricing/evidence ownership checks to
`test_runpod_pricing_architecture.py`. Keep provider API shape and lifecycle
checks in `test_runpod_architecture.py`. Do not change assertions, production
code, or test invocation policy.

## Consequences

- Contributors can run pricing ownership checks independently from provider
  shape checks.
- Existing full-suite collection keeps both groups in CI.
- The boundary follows the pricing domain without introducing a fixture or
  test-runner abstraction.

## Validation

Run both architecture modules and the RunPod pricing behavior modules, then
the full Python suite and exact-head CI.
