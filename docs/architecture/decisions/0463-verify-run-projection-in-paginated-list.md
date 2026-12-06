# ADR 0463: Verify run projections in the paginated list

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment read-model maintainers

## Context

The legacy run list and individual status/result reads pass persisted runs
through `project_public_run`, which revalidates candidate-bound success
evidence. The cursor-paginated agent list instead returned the persisted state
directly. A corrupted or unverifiable candidate result could therefore appear
successful in `experiment_list` while `experiment_status` reported failure.

## Decision

The paginated list uses the same `project_public_run` authority before
projecting each row. State filters apply to this verified public state. Because
a persisted `succeeded` candidate may project to `failed`, the failed filter
selects both persisted failed and succeeded rows, then filters after
verification. Pagination cursors advance over the inspected database page so
filtered-out rows are not reprocessed.

## Consequences

- Unfiltered list and individual reads agree on candidate-result integrity.
- `state=succeeded` excludes invalid candidate successes; `state=failed`
  includes them.
- Public response fields and cursor format remain unchanged.
- The list read performs bounded candidate receipt verification for each row
  in its requested page, as required by its trust contract.
