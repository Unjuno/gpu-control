# ADR 0456: Give Gateway run lifecycle tools a use-case owner

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment API maintainers

## Context

`experiment_api.invoke` was responsible for public tool dispatch and the
response projection for status, result, and cancellation. That branch combined
owner-scoped service access, cleanup state, bounded log projection, and result
omission/simulation outcomes with unrelated prepare, submit, listing, and
artifact operations.

## Decision

`experiment_run_api.invoke_run_tool` owns the status, result, and cancellation
tool use cases. It validates the run input, uses the existing owner-scoped
service operations, and projects the durable result and cleanup state into the
existing response contract. The general `experiment_api.invoke` keeps the
external tool names and delegates to that owner. Artifact retrieval stays with
its artifact-specific implementation.

An architecture contract prevents the dispatcher from reacquiring run input
validation or lifecycle projection. Existing response-contract and lifecycle
tests continue to exercise the public dispatcher.

## Consequences

- Status, result, and cancel response semantics are reviewed together.
- Owner authorization, cleanup reporting, bounded log behavior, and all
  external tool and response contracts remain unchanged.
- The Gateway graph gains one cohesive lifecycle owner; no provider, storage,
  or execution policy is introduced.
