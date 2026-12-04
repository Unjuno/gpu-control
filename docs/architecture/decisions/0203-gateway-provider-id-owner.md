# ADR 0203: Give Gateway provider IDs one lexical owner

Status: accepted

## Context

Gateway provider identifiers used one bounded lowercase ASCII grammar, but
that rule was repeated across persistence guards, Pydantic contracts, workload
configuration, and provider-scoped key IDs. Such copies can drift and make
reviewers check multiple independent validators for the same concept. The
reusable Python core deliberately accepts a different provider grammar and is
not the owner for Gateway's persisted identifier syntax.

## Decision

`gpu_gateway.provider_identity` owns the Gateway provider ID pattern and exact
runtime predicate. Gateway contracts and workload configuration consume its
anchored field pattern; persistence and receipt boundaries use the predicate
or compose their larger key-ID pattern from the same grammar. The Python core
provider grammar remains separate because its accepted language differs.

## Consequences

- Gateway provider ID bounds and character rules have one source.
- Existing valid identifiers and composed provider/adapter key IDs retain
  their accepted syntax.
- Contract and source tests guard the owner boundary against copied regexes.
- This is a source-level change only; no persisted values, migrations,
  credentials, provider state, or deployments are changed.
