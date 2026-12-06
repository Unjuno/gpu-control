# ADR 0357: Give Gateway run cleanup state one owner

## Status

Accepted

## Context

Gateway-owned run results use a cleanup state distinct from provider cleanup
claims. The Gateway vocabulary (`unknown`, `pending`, `complete`, and
`not_required`) was repeated across the result schema, worker, recovery,
service, API, and provider-account lease persistence. Similar words in the
provider lifecycle contract have different meanings and must not be merged.

## Decision

`gpu_gateway.run_state` owns the Gateway cleanup-state values, the typed
`RunCleanupState`, and the settled-state subset. Runtime consumers import that
authority. Provider cleanup claim vocabularies stay in
`provider_lifecycle_contract`; applied migration SQL remains immutable.

## Consequences

- Gateway result validation and persistence share one cleanup vocabulary.
- Provider-facing cleanup evidence keeps its distinct semantics.
- The change does not alter stored values, API output, migrations, or runtime
  provider behavior.
- A contract test guards the canonical owner and consumers.
