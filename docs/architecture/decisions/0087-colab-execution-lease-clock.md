# ADR 0087: start the Colab execution lease at dispatch

## Status

Historical: implemented only in the retired Colab route; current scope is
governed by [ADR 0142](0142-authoritative-colab-retirement.md).

> No active Colab execution code or setup is supported by this repository.

## Context

Colab runtime creation and session setup happen before `execute_code` is
dispatched. The lifecycle used one request-start timestamp for these operations
and for the execution lease. Runtime creation can take up to 600 seconds while
the lease lasts 630 seconds, so ordinary provisioning time could leave little
lease for a legitimate execution. A concurrent status request could then treat
the active execution as expired and delete its runtime.

## Decision

Sample the live clock at each lifecycle transition. Create the execution claim
immediately before dispatching `execute_code`, and sample the clock again after
the provider response before accepting it under that claim. Preserve explicit
fixed-time injection for deterministic callers and tests; add an injected clock
function for tests that model elapsed time across asynchronous provider calls.

## Consequences

- Runtime and session startup do not consume the execution lease.
- Concurrent status requests keep an in-flight execution alive until its
  dispatch-relative lease expires.
- A response received after the claim actually expires remains fenced and is
  not retried as user code.
- Clock use remains deterministic in tests without freezing production time at
  request entry.
