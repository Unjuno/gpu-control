# ADR 0242: Give Gateway artifact reads a focused contract owner

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Gateway test organization

## Context

`gateway/tests/test_artifact_storage.py` covered filesystem readiness probes,
durable content-addressed storage, MCP artifact reads, pruning, and worker
pruning cadence. The MCP read cases exercise a distinct externally visible
contract: a caller receives bounded artifact chunks only for its own run and
listed, unexpired artifacts. Locating that authorization contract among
filesystem and cleanup tests obscured the Gateway API boundary.

## Decision

Move the two MCP artifact-read cases, with their existing assertions and
fixtures, into `gateway/tests/test_artifact_read_contract.py`. Keep storage,
filesystem readiness, and pruning behavior tests in
`gateway/tests/test_artifact_storage.py`. Assign the new module exactly once
to the Gateway API-contract manifest.

## Consequences

Contributors can run the artifact-read authorization and response contract
without loading filesystem-probe or pruning tests. The test files align with
the separate API and artifact-storage responsibilities. This changes no
runtime behavior, storage format, authorization rule, or public schema.

## Verification

The focused artifact and Gateway manifest-ownership tests pass. The full
Gateway API-contract manifest passes with 519 passed and 1 skipped. The
independent module-boundary review and exact-head CI results are recorded in
the refactoring-progress ledger.
