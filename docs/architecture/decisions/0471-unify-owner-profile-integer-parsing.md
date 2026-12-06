# ADR 0471: Unify owner-profile integer parsing

- Status: accepted
- Date: 2026-12-06
- Decision owners: Modal owner-training configuration maintainers

## Context

Owner-training profile setup and readiness both parsed bounded decimal values
using the same canonical spelling rule, but implemented the regular expression
and conversion separately. The inputs have different type contracts:
environment settings are strings, while the normalized readiness projection
also accepts an exact Python integer.

## Decision

Use `_profile_integer` as the one owner for the bounded decimal grammar and
conversion. Keep its default string-only behavior for environment reads; allow
an exact integer only at the normalized readiness boundary. Booleans and
noncanonical numeric strings remain invalid.

## Consequences

- The numeric spelling rule cannot drift between profile construction and
  readiness parsing.
- The two boundaries retain their distinct input-type contracts.
- Profile limits, fingerprinting, admission behavior, and public readiness
  output are unchanged.
