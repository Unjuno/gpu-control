# ADR 0286: Result-policy positive-integer validation owner

**Status:** Accepted for the source candidate

## Context

`_parse_result_policy` and `ResultPolicy.validate_shape` enforced the same
positive-integer rule, including rejecting booleans and preserving the same
field-specific `ResultContractError`. The runtime shape check repeated the
rule already owned by `_positive_int`.

## Decision

`results._positive_int` is the sole positive-integer validator for result
policy fields. `ResultPolicy.validate_shape` delegates each configured limit
to it. An AST contract prevents the class from reintroducing local integer and
boolean checks.

## Consequences

YAML parsing and direct construction of `ResultPolicy` now share the same type,
range, and error-message behavior. The separate aggregate consistency checks
remain in `ResultPolicy.validate_shape` because they express relations among
fields rather than scalar validation.
