# ADR 0074: Share provider observation acceptance cases across runtimes

## Status

Accepted

## Context

The Modal adapter validates provider observations before translating them into
the public response envelope. The Worker independently validates remote
responses before persisting them. These are separate trust boundaries and must
not be collapsed into a shared runtime helper. The lifecycle vocabulary is
already generated from one contract, but the two validation paths did not run
the same representative observation inputs.

## Decision

Keep validation in each runtime and add
`contracts/provider-observation-cases.json` as a shared conformance fixture for
supported provider states, recognized cleanup claims, matching run identity,
and rejection of unsupported states, unknown cleanup claims, and mismatched
nested run identity. Both runtime test suites execute these cases at their own
boundary.

Modal remains responsible for provider observation semantics and confirming
cleanup after calling the backend cleanup operation and checking that the
provider resource is gone. Worker remains responsible for checking response
identity and size before persistence. The fixture tests acceptance parity; it
does not make cleanup claims authoritative or replace either runtime's
boundary checks.

## Consequences

- A change to the shared observation acceptance contract must pass in both
  JavaScript and Python.
- Error translation, persistence behavior, and provider cleanup remain owned
  by their respective layers.
- This is conformance coverage, not a complete versioned schema for all
  observation payload fields; artifact, capability, and cleanup-receipt
  contracts remain separate A10 work.
