# ADR 0147: Keep lifecycle state ordering in the shared contract

## Status

Accepted

## Context

The generated provider lifecycle contract already owned the accepted state sets,
but Worker runtime modules repeated progression ranks for delegated provider
state, delegated cleanup, Modal training observations, and Modal training
cleanup. Updates could therefore change the allowed states without updating the
monotonic persistence rules in every caller.

## Decision

Keep each state domain distinct while moving its ordered values into the same
canonical JSON contract. Generate the sets and ordering maps for Worker and
Modal runtimes. Delegated observations continue to use provider-state ordering;
owner training continues to use its own observation and cleanup domains. The
shared contract defines data, while the domain modules retain transition
behavior and persistence policy.

## Consequences

- Lifecycle ordering and accepted values change together from one source.
- Worker and Modal generated modules stay mechanically synchronized.
- Training and delegated-provider transitions remain separate where their
  semantics differ.
- This does not change stored states, apply a migration, or prove live release
  behavior.
