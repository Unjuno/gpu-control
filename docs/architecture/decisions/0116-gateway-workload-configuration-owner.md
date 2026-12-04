# ADR 0116: Give Gateway workload configuration one owner

**Status:** Accepted
**Date:** 2026-12-01

## Context

`gateway/gpu_gateway/config.py` combined service settings with the operator-owned
workload manifest, workload-registry source selection, and registry loading.
Those concepts have different change owners: service settings describe Gateway
and provider connections, while workload configuration defines the executable
workload contract and how its trusted registry is loaded. Production and test
callers imported both concepts through the same module, and registry environment
reads were attributed to the general settings owner.

## Decision

Move `Workload`, `WorkloadRegistrySource`, `workload_registry_source`, and
`load_workloads` to `gpu_gateway.workload_config`. Keep service and provider
settings in `gpu_gateway.config`. Migrate production and test callers to the
canonical owner and remove the previous definitions without retaining a
forwarding facade.

The workload schema, registry precedence/default behavior, environment
variable names, validation rules, provider admission, and external/persisted
contracts do not change. Settings continue to own their current configuration
and validation contract.

## Consequences

- Workload schema and registry loading have one discoverable module owner.
- Service settings no longer import Pydantic workload validation concerns.
- The configuration ownership tests enforce registry environment ownership
  and assert that the old module exports no workload compatibility aliases.
- Gateway implementation imports remain acyclic.

## Validation

The full Gateway suite passes; the Gateway/core package-boundary cycle and
dependency-direction checks pass; compileall and `git diff --check` pass. The
Gateway AST graph is acyclic at 52 implementation modules and 148 explicit
runtime import edges. Source commit `8d80869` is pushed to PR #72. After
explicitly reloading the GitHub PR page, exact-head workflows pass: CI
`46492692625`, Project bridge `46492692634`, and Gateway contracts
`46492692787`. No provider, credential, budget, admission, deployment, or
experiment state changed.
