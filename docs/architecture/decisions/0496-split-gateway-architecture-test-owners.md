# ADR 0496: Split Gateway architecture test owners

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** root Python architecture tests for the legacy Gateway boundary.

## Context

`tests/test_gateway_architecture.py` had grown to 652 lines and combined three
independent contracts: worker lifecycle delegation, Gateway domain contract
ownership, and cross-module private API enforcement. Contributors changing one
boundary had to navigate and merge edits in the same broad test module.

## Decision

Move the existing tests into three focused modules:

- `test_gateway_worker_architecture.py` owns worker lifecycle and run-state
  delegation checks.
- `test_gateway_contract_ownership_architecture.py` owns schema, registry,
  identity, PKCE and capability projection ownership checks.
- `test_gateway_private_api_architecture.py` owns module-local private API
  checks and their scanner fixtures.

Keep test names and assertions unchanged. Keep all three modules under root
pytest discovery and name each in the repository-map reproduction command.
Do not add another shared test framework or runtime abstraction.

## Consequences

- Each change area has a smaller test owner with a direct local command.
- The shared AST scanner remains in `tests/_architecture_support.py`.
- Test collection and runtime behavior remain unchanged; the split alone does
  not prove those contracts are complete.
