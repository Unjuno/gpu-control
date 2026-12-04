# ADR 0246: split Python architecture guards by contract

## Status

Accepted for the isolated A226 refactoring batch.

## Context

`tests/test_package_boundaries.py` had grown to 835 lines and 29 test
functions. It contained reusable-core import rules, Gateway dependency and
lifecycle rules, RunPod provider boundaries, workload import isolation, and
cross-package canonical-contract ownership checks. Independent changes to
these areas all touched the same module, increasing review overlap and making
test ownership harder to discover.

## Decision

Move the existing test functions unchanged into four contract-focused modules:

- `test_import_graph_boundaries.py` owns core/Gateway dependency direction,
  acyclic import checks, and workload import isolation.
- `test_gateway_architecture.py` owns Gateway composition and lifecycle
  delegation boundaries.
- `test_provider_architecture.py` owns RunPod client/version and provider
  contract boundaries.
- `test_core_contract_ownership.py` owns shared Python control-plane codec,
  validation, and hardening-policy ownership rules.

Keep the shared AST scanners and graph builder in the non-test helper
`tests/_architecture_support.py`. Delete the former monolithic test module
after the moved 29 test ASTs match the original exactly and the full suite
passes. Do not split the production package or introduce a generic architecture
framework as part of this change.

## Consequences

- Each architecture rule has a smaller test module aligned with its code
  boundary, reducing parallel-edit collisions and review navigation.
- Shared syntax analysis stays in one helper; source inventory and graph
  semantics are not duplicated across test files.
- Test names and ASTs remain unchanged, so test behavior and collection
  semantics are preserved.
- This is test architecture only. It does not prove that every architecture
  rule is currently complete or that source/runtime behavior changed.
