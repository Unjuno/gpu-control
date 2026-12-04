# ADR 0182: Give persisted cost values one invariant owner

## Status

Accepted

## Context

`CostEvidence.additional_cost_usd` and `ResultV2.known_cost_usd` independently
checked the same numeric invariant: optional USD values must be finite and
nonnegative when present. `PlanV2.max_cost_usd` is required and already has
authoritative `ge`/`le` field bounds; its separate finite/nonnegative validator
was redundant because Pydantic applies those constraints before the validator.

## Decision

`contracts.py` owns the shared finite, nonnegative `Decimal` predicate for the
two optional amounts and removes the unreachable plan validator. The plan's
bounded field constraints remain authoritative. Optionality, existing error
wording, and all field-specific constraints are retained. Contract regression
tests feed NaN, infinity, and negative values through all three persisted
fields and retain `None` for unknown optional amounts.

## Consequences

The numeric invariant for optional reported amounts can be changed in one
place without conflating cost evidence and observed results. The approved plan
ceiling relies on its narrower bounded field contract. Serialized data and
validation outcomes remain unchanged.
