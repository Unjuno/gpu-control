# ADR 0455: Give Gateway experiment listing a read-model owner

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment API maintainers

## Context

`experiment_api.invoke` owned both public tool dispatch and the full
owner-scoped experiment list implementation: input validation, cursor
encoding/decoding, filter construction, stable page ordering, and response
projection. The list cursor is bound to the authenticated owner and uses
`(created_at, run_id)` as a stable descending key.

## Decision

`experiment_list.list_experiments` owns validation and the complete paginated
read model. It owns the cursor helpers, owner predicate, supported filters,
ordering, and projection. `experiment_api.invoke` retains the public tool name
and routes to this owner. Tests of cursor internals import the owning module;
the facade does not re-export those helpers.

An architecture contract requires the list module to own its query and cursor
implementation, and prevents those details from returning to the dispatcher.

## Consequences

- List authorization, cursor binding, filters, ordering, and projection are
  reviewed together in one module.
- The public MCP tool, response shape, pagination behavior, and authorization
  remain unchanged.
- The module graph gains one cohesive owner module; no provider, storage, or
  execution policy is introduced.
