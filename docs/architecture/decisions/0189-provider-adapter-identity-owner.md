# ADR 0189: Give provider adapter identity checks one owner

## Status

Accepted.

## Context

The lifecycle controller and result finalizer independently read and validate
`ProviderAdapter.provider_name`, bind it to the persisted plan/receipt, and
validate returned provider job IDs. The finalizer's provider-name check did
not enforce the controller's trimmed-text and length contract. Both paths
used matching job-ID rules but kept duplicate helpers.

## Decision

Make `gpu_control.providers.base` the owner of adapter-to-plan/receipt binding
and provider job-ID checks. Its adapter validator uses the canonical provider
identifier predicate and optionally binds the value to an expected
plan/receipt. The shared identifier grammar is owned separately by
`gpu_control.validation` (ADR 0190). The result-capture model uses that same
predicate. Both controller and finalizer consume the common rules.

## Consequences

- Adapter identity binding and job-ID acceptance rules no longer vary between
  submit, status, cleanup, result collection, and pre-cleanup capture.
- Existing controller errors and field limits are preserved; finalization now
  rejects malformed adapter names before reading result data.
- A package-boundary test guards the shared owner and its callers.
- No provider routing, budget, authorization, lifecycle transition, or
  persistence policy changes.
