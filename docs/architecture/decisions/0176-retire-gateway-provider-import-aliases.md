# ADR 0176: Retire Gateway provider import aliases

## Status

Accepted

## Context

The canonical Kaggle and Hugging Face implementation lives in
`sites/gpu-control-sites/modal/provider_runtime/` and is loaded through
`gpu_gateway._provider_runtime`. Five top-level `gpu_gateway.*` modules only
re-exported those canonical module objects. Before A299, domain tests were the
remaining local imports. A299 migrated them, and a complete repository search
found no source, workflow, packaging, or documentation contract requiring the
old module paths. The Gateway package is retained for local compatibility
tests and is not a deployed production service.

## Decision

Delete the five top-level provider aliases and the test that only asserted
their module identity. Keep the canonical loader and provider-runtime
contracts. Add a focused architecture test that rejects restoration of the
retired files or imports through the old paths. Reintroduce an alias only if a
concrete external caller or approved public import contract is identified.

## Consequences

- Gateway has one import namespace for the shared provider implementation.
- The implementation and its packaging remain unchanged.
- Undocumented external imports to the old paths would break; no such contract
  was found in the repository. A future verified caller requires an explicit
  compatibility decision.

## Validation

Run the Gateway provider runtime, Kaggle, Hugging Face, registry, and workload
contracts; the namespace architecture test; Gateway test-module CI ownership;
and the architecture decision link check.
