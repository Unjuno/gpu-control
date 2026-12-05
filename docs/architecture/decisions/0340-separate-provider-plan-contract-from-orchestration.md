# ADR 0340: Separate provider plan contract from orchestration

- **Status:** accepted and implemented in source.
- **Date:** 2026-12-05
- **Scope:** the Sites-owned Modal provider adapter's fixed-workload plan and
  submission contract.

## Context

`provider_adapter_core.py` combined pure validation and canonical construction
of fixed-workload plans with provider dispatch, lifecycle observation,
cancellation, cleanup, and result retrieval. The same module therefore owned
both the exact protocol contract and the effects that consume it. Changes to a
plan rule required reading and testing a large orchestration module, while
callers imported validation helpers from that module.

## Decision

- `provider_adapter_contract.py` is the sole owner of fixed-workload input
  validation, plan construction and fingerprinting, submission authorization
  validation, run-ID validation, and MCP result-envelope construction.
- `provider_adapter_core.py` owns provider selection and lifecycle orchestration
  and composes the contract module through its small public functions.
- Modal backend, submission, and contract tests import the authoritative
  contract module directly. No compatibility re-exports or duplicate validators
  remain in the orchestration module.
- The plan fields, serialized response shapes, provider operations, persistence,
  and external behavior remain unchanged.

## Consequences

Plan and authorization rules can be tested without provider effects, while
provider orchestration can evolve without owning a second interpretation of
those rules. The import direction is one-way: the orchestration module depends
on the contract module, and the contract module does not depend on orchestration
or provider lifecycle code.

## Validation

The Modal adapter contract, core behavior, submission, backend, and packaging
tests verify the extracted ownership and preserved protocol. The guarded Modal
import graph and repository map record the new module and dependency edge.
External provider calls, credentials, settings, budgets, deployments, and
experiments are outside this change.
