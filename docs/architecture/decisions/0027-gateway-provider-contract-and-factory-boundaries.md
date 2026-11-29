# ADR 0027: Separate Gateway provider contracts from adapters and composition

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** Gateway provider adapter construction and shared Python contracts.

## Context

`local_backend.py` imported provider observations and artifacts through
`backends.py`, which owns concrete provider adapters. `backends.py` also owned
`build_backends` and imported the registry from inside the factory. The
registry imports concrete adapters, creating an implementation/registry
cycle, while the worker mixed adapter contracts and worker composition.

## Decision

- `backend_contracts.py` owns provider observations, artifact payloads, and
  adapter protocols. It must not import provider implementations or
  orchestration.
- `backends.py` owns concrete adapter implementations and imports the shared
  contracts. Its imported contract names remain available for existing
  repository imports.
- `backend_factory.py` composes the registry's enabled adapter factories for
  the worker. Repository call sites use this module for `build_backends`.
- The local container adapter and worker import contracts from the contract
  owner. The package-boundary test enforces these selected dependency edges.

## Consequences

- Adapter implementations, shared protocols, and worker composition have
  distinct owners.
- Existing imports of contract types from `backends.py` resolve to the same
  class objects. Internal `build_backends` callers move to
  `backend_factory.py`.
- The independent OAuth/store strongly connected component remains tracked in
  the refactoring backlog; this decision does not claim Gateway-wide acyclicity.

## Revisit when

- Another worker composition concern is added to the provider adapter module;
- a new provider contract requires behavior outside the shared contract module;
- Gateway's remaining OAuth/store cycle is resolved and the graph guard can be
  expanded to the full implementation package.
