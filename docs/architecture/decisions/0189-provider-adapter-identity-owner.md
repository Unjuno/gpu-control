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

Make `gpu_control.providers.base` the owner of provider adapter identity and
provider job-ID checks. Its adapter validator enforces the canonical provider
identifier syntax and optionally binds the value to an expected plan/receipt.
The result-capture model uses the same canonical identifier predicate. Both
controller and finalizer consume these functions.

## Consequences

- Provider name and job-ID acceptance rules no longer vary between submit,
  status, cleanup, result collection, and pre-cleanup capture.
- Existing controller errors and field limits are preserved; finalization now
  rejects malformed adapter names before reading result data.
- A package-boundary test guards the shared owner and its callers.
- No provider routing, budget, authorization, lifecycle transition, or
  persistence policy changes.
