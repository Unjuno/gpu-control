# ADR 0328: Validate effective GPU policy values without coercion

## Status

Accepted

## Context

`policy.validate_against_policy()` returns the effective limits consumed by the
paid-execution plan builder and RunPod catalog selector. Those final consumers
are security boundaries: they must not treat Python booleans, floats, or
numeric strings as the integer limits that the policy parser requires. The
RunPod selector previously used `int()` for the VRAM minimum and equality for
the one-GPU count; the plan builder used `int()` for count/runtime and broadly
parsed the cost value.

## Decision

The approved-plan builder and RunPod catalog-offer selector validate effective
policy mappings at their own boundary without coercion. GPU count, runtime,
and VRAM minimum must be positive integers with booleans excluded; the paid
plan cost ceiling must be a finite positive decimal string. Non-mapping input
fails with the owning domain error. This preserves the existing mapping
contract returned by `validate_against_policy()`.

## Consequences

- A malformed or hand-built effective policy cannot widen a paid plan's limits
  through Python's boolean/integer equivalence or numeric coercion.
- RunPod pricing and paid-plan construction enforce the same scalar types as
  the canonical policy parser.
- The existing public dictionary shape and valid policy values remain
  unchanged.

## Validation

`tests/test_execution.py` and `tests/test_runpod_pricing.py` cover booleans,
floats, numeric strings, zero values, and non-mapping effective policies. The
full Python suite passes on the source candidate.
