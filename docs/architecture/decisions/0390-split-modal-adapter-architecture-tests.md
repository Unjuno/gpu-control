# ADR 0390: Split Modal adapter architecture tests by owner

## Status

Accepted

## Context

`test_provider_adapter_packaging.py` combined three independent contracts:
which sources enter the deployed image, which modules own shared syntax/config
and pure plan rules, and how lifecycle/provider resources are wired. Its name
and CI assignment therefore hid its actual scope and made focused failures
harder to locate.

## Decision

Keep image contents and compatibility packaging checks in
`test_provider_adapter_packaging.py`. Move single-owner and pure-contract
checks to `test_provider_adapter_architecture.py`. Move lifecycle, resource,
and provider-route wiring checks to `test_provider_adapter_wiring.py`. Run all
three suites in the existing Gateway provider-runtime CI step and guard that
assignment from the packaging suite.

## Consequences

- Each test module names the contract it owns; assertions and runtime code are
  unchanged.
- CI continues to cover all moved checks in the same job and environment.
- The split is organizational only and provides no new runtime or deployment
  evidence.
