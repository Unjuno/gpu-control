# ADR 0088: keep one Modal Python lifecycle contract copy

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The shared lifecycle-state JSON generated two identical Modal Python modules:
one at the Modal root and one inside `provider_runtime`. The only consumer of
the root-level copy was `provider_adapter_core.py`; that module already imports
the packaged `provider_runtime` namespace for artifact contracts. The adapter
packages the whole Modal root, so both copies were available in deployment.

## Decision

Use `provider_runtime.provider_lifecycle_contract` from the adapter core and
tests. Keep the Worker JavaScript contract and one packaged Modal Python
contract generated from the shared JSON. Delete the unused root-level generated
copy, and add a packaging assertion that it stays absent.

## Consequences

- The cross-language JSON remains the source of the lifecycle state values.
- Modal runtime and adapter validation consume the same Python module object.
- The generated contract no longer depends on duplicate files in two Modal
  import namespaces.
- Existing public provider states and cleanup behavior are unchanged.
