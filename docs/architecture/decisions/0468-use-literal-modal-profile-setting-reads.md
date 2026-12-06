# ADR 0468: Use literal Modal profile setting reads

- Status: accepted
- Date: 2026-12-06
- Decision owners: Modal provider configuration maintainers

## Context

`owner_training_profile_settings` accepted environment-variable names through
a local `integer(name)` helper. The environment ownership scanner needed a
special case that interpreted calls to that generic helper as environment
reads. This duplicated knowledge of the parser's implementation inside the
scanner and weakened the normal literal-read contract.

## Decision

Make the integer parser accept a value, and read each owner-training setting
directly with its literal name at the call site. Remove the scanner's
`integer("OWNER_TRAINING_...")` special case. Environment ownership remains
derived from actual environment access syntax and the declarative ownership
manifest.

## Consequences

- Owner-training environment reads use the same statically named path as other
  Modal settings.
- The ownership test fails if one of these setting names is unregistered or
  read from an unowned module without a parser-specific exception.
- Numeric validation and accepted values are unchanged.
- Fixed-key environment projections remain separately tested against the
  manifest; this decision does not claim arbitrary dynamic data-flow coverage.
- No deployment setting, credential, provider resource, or runtime behavior is
  changed.
