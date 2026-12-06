# ADR 0110: Give Gateway experiment contracts and readiness projection explicit owners

- **Status:** implemented
- **Date:** 2026-12-01
- **Scope:** Python Gateway experiment MCP contracts and capability read model

## Context

`experiment_api.py` combined transport-facing operation dispatch with strict
input schemas and a large read-only projection of provider, worker, storage,
capacity, and workload readiness. `protocol.py` also imported the schemas
through the operation facade. This made schema ownership implicit and forced
readiness logic to live beside prepare, submit, cancellation, and artifact
lifecycle code.

## Decision

1. `experiment_api_contracts.py` owns strict request models and the shared
   versioned response-envelope builder. The protocol imports schemas from this
   module directly.
2. `experiment_capabilities.py` owns the owner-scoped current-readiness
   projection, including its existing fail-closed evidence and blockers.
3. `experiment_api.py` remains the stable operation facade and imports the
   contracts and read model it composes. Its `invoke` name and public response
   shapes remain unchanged; imported schema names remain available through the
   facade for existing Python callers.
4. Provider, budget, admission, persisted run, and external MCP schemas remain
   distinct authorities. This module split does not synchronize or redefine
   them.

## Consequences

- MCP schema discovery no longer depends on importing the operation facade.
- Capability composition can evolve and be reviewed apart from execution
  lifecycle handling.
- The source change adds two Gateway modules and preserves the current tool
  contract. A static test protects the ownership boundary.

## Evidence and limits

Gateway tests verify capability, lifecycle, admission, artifact, and protocol
behavior. The Gateway import graph remains acyclic under the repository's
static guard. This does not prove that a deployed Gateway or ChatGPT client is
currently available.
