# ADR 0307: normalize owner-training cleanup state

## Status

Accepted

## Context

The registered-provider adapter and generated cross-runtime lifecycle contract
use `cleanup_state`. Owner-selected training had a parallel `cleanup` field in
the Modal backend, a separate Worker acceptance check, and persisted that old
name in D1. The public response and SQL state already used `cleanup_state`, so
the training path had two spellings for one domain concept. Arbitrary values
could also pass through the cleanup-pending response without the generated
state validation.

Modal Dict and D1 may contain terminal observations written by older
deployments. Their compatibility path must remain readable while new writes
converge on one field.

## Decision

Use the generated `PUBLIC_CLEANUP_STATES` vocabulary as the accepted state
authority. Owner-training Modal responses, Worker responses, and new D1 result
records use `cleanup_state`. A shared Worker domain normalizer validates that
field and accepts the historical `cleanup` alias only when reading older
adapter and D1 records. If both fields are present they must agree; unknown
values and conflicts fail closed. Historical reads are projected into the
canonical field and never cause new legacy-field writes.

Use the same JSON conformance cases in the Worker and Modal lifecycle tests so
the two runtime normalizers remain aligned. Provider-specific cleanup receipts
remain separate because they prove resource-specific facts beyond this status
vocabulary.

## Consequences

- New training observations and terminal D1 results match the public lifecycle
  contract.
- Existing durable records with `cleanup` remain readable as
  `cleanup_state`; invalid or conflicting records cannot claim confirmed
  cleanup.
- `cleanup` remains only as a bounded compatibility read path until historical
  state no longer needs it.
