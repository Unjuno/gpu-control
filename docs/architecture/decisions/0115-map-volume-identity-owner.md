# ADR 0115: give MAP Volume names one configuration owner

## Status

Accepted for the A232 architecture batch.

## Context

The MAP checkpoint Volume name was already owned by
`map_training_configuration.py`, but the corpus Volume name remained a literal
in `map_training_app.py`. This split the identity of two resources belonging
to one MAP deployment profile and left the documented ownership incomplete.

## Decision

Move the corpus Volume name into `map_training_configuration.py` beside the
checkpoint Volume name. The MAP app consumes both constants. A source contract
requires exactly those two named Volumes, requires `create_if_missing=False`,
and checks the architecture inventory for the same resource names and
provisioning policy.

## Consequences

- MAP Volume identity changes have one configuration owner.
- The app cannot silently create either durable Volume under an unexpected
  name or provisioning policy without a test update.
- These source checks do not establish that the Modal account currently has
  either Volume or prove its contents, retention, or access controls.
