# ADR 0472: Isolate Modal provider observation lifecycle

- Status: accepted
- Date: 2026-12-06
- Decision owners: Sites provider adapter maintainers

## Context

`ProviderAdapter` combined fixed-workload capabilities and submission with the
provider-facing status, result, cancellation, cleanup, and public observation
projection. Those lifecycle operations form one cohesive responsibility but
were mixed into the adapter's broader request dispatcher.

## Decision

Give provider observation, cancellation, cleanup verification, and their
public result projection one owner in `provider_adapter_observation.py`.
`ProviderAdapter.invoke` routes the existing status, result, and cancel tool
contracts to that operation and injects its provider-backend resolver. Keep
plan validation, submission, provider capability projection, and artifact
retrieval in their existing owners.

## Consequences

- The adapter dispatcher no longer implements provider observation policy.
- Backend capture, cancel, cleanup, and clean-state calls have one owner in
  the fixed-provider adapter layer.
- Provider-specific cancellation limits, cleanup requirements, and public
  result behavior retain their existing contracts.
- An AST architecture test prevents these lifecycle operations from
  reappearing in the dispatcher or submission coordinator.
