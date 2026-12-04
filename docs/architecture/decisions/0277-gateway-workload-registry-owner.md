# ADR 0277: Give Gateway workload contracts and registry loading one owner

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

`config.py` combined deployment environment parsing with the immutable operator
workload contract and workload registry source/loader. Most Gateway modules
need either deployment settings or the trusted workload catalog, and the
combined module obscured the ownership boundary.

## Decision

`workload_registry.py` owns `Workload`, `WorkloadRegistrySource`,
`workload_registry_source()`, and `load_workloads()`. `config.py` owns
`Settings` and its deployment environment parser. Runtime and test consumers
import each concept from its owner; the former `config.*` names are not
re-exported.

The workload environment inputs are read only by the registry owner. Their
inline JSON precedence, file fallback, unconfigured demo default, item bound,
schema validation, and errors remain unchanged.

## Consequences

- Operator workload policy can evolve independently of deployment settings.
- Environment ownership evidence points to the code that resolves the registry.
- Settings parsing no longer imports Pydantic's workload schema machinery.
- A structural contract rejects duplicate definitions or stale config imports.

## Verification

The complete Gateway test suite and Gateway architecture/import-graph guards
pass. Tests preserve inline/file/default registry behavior and workload
validation contracts; the current Gateway module graph is acyclic.
