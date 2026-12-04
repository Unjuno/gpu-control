# ADR 0181: Give signed authorization money strings one parser owner

## Status

Accepted

## Context

`paid_authorization_bridge.py` and `credit_authorization_bridge.py` independently
implemented the same canonical decimal-string grammar, `Decimal` conversion,
and finite-value check. The authorization domains intentionally differ after
parsing: paid authorization requires a positive ceiling, while credit
authorization permits zero for its out-of-pocket ceiling and applies further
field-specific policy.

## Decision

`authorization_money.parse_authorization_money` owns only the shared lexical
form and conversion. It returns `None` for invalid input; callers retain their
domain-specific minimum rules, error classes, and messages. A Gateway contract
test checks the accepted/rejected lexical vectors, zero-policy distinction,
and that both bridges call the single parser.

## Consequences

This removes duplicate lexical policy without merging the distinct paid and
credit authorization semantics. Existing signed bytes and accepted canonical
money strings remain unchanged.
