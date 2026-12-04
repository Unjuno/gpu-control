# ADR 0309: share persisted owner-training result decoding

## Status

Accepted

## Context

The individual training-status path and the training-source list both decode
the durable `provider_result_json` column. They independently enforced a
size bound, parsed JSON, checked terminal states, and interpreted the cleanup
alias. That duplicated read contract could make the same saved run appear
terminal in one tool and dispatching in another.

## Decision

Use one Worker domain function to decode persisted owner-training provider
results. It accepts only bounded JSON objects with a terminal state and
confirmed cleanup, canonicalizes the historical `cleanup` alias, and returns
`null` for malformed, oversized, nonterminal, unconfirmed, or contradictory
records. Status and list continue to apply their own row-level lifecycle
requirements, including the durable cleanup timestamp, after decoding.

## Consequences

- Status and list share the same provider-result interpretation.
- Historical result compatibility remains read-only and bounded.
- Row-level cleanup timestamp semantics remain owned by their callers because
  they come from separate D1 columns and are not encoded in the provider result.
- A focused architecture check prevents the two callers from regaining
  separate JSON decoding implementations.
