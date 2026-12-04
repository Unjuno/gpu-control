# ADR 0213: Name the Gateway provider-active run-state subset

Status: accepted

## Context

The worker, provider-account lease store, submit idempotency, and delegated
submission validation repeated the same Gateway run-state subset for work with
a provider operation in flight or requiring reconciliation. The labels belong
to Gateway-owned run rows; provider observations remain a separate state
machine.

## Decision

`gpu_gateway.run_state.PROVIDER_ACTIVE_RUN_STATES` owns the ordered subset
`submitting`, `submit_unknown`, and `running`. All Gateway consumers use this
named subset. Queue eligibility and terminal states remain separate concepts.

## Consequences

- The active provider-operation subset cannot silently drift among consumers.
- Worker recovery and provider-lease queries keep their existing order and
  accepted state membership.
- No persisted state, SQL schema, provider behavior, or public value changes.
