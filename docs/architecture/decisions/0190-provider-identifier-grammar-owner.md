# ADR 0190: Give the canonical provider identifier grammar one owner

## Status

Accepted.

## Context

Approved execution plans, human authorization evidence, and provider adapters
each validate the same lowercase provider identifier grammar. The plan and
authorization models maintained separate regular expressions, while adapter
and result-capture code had just introduced another copy during consolidation.
Capability evidence has a deliberately narrower grammar and is a distinct
contract.

## Decision

Make `gpu_control.validation.is_canonical_provider_identifier` the single
owner of the shared provider identifier syntax. Execution plans, human
authorization, adapter validation, and result capture consume it. Keep
capability evidence's narrower provider grammar local because its accepted
language is not identical.

## Consequences

- Plan, human authorization, and provider adapter identity cannot drift on
  casing, punctuation, leading characters, or identifier length.
- Existing domain-specific error types and messages remain owned by their
  respective models.
- Capability evidence keeps its distinct, stricter input contract.
- The package-boundary test rejects duplicate shared-grammar definitions and
  requires each consumer to import the canonical predicate.
