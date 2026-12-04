# ADR 0085: one default clock for RunPod provider boundaries

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

RunPod adapters, result transport, and create authorization each defined the
same default clock with `datetime.now(timezone.utc)`. This duplicated source
of wall-clock time could drift and left one provider family with several
implementations of the same default behavior. Those boundaries also accept
injected clocks for deterministic testing and controlled observation.

## Decision

`gpu_control.providers.runpod_clock.utc_now` is the single default RunPod clock
owner. All RunPod provider boundaries that need current wall-clock time use it.
Clock injection remains supported where it already exists; the live-create
authorization check uses the same owner directly.

The clock module is a dependency-free leaf instead of living in
`runpod_time.py`, whose provider-specific error translation depends on the
REST v2 error type and would create an import cycle with the live gate.

## Consequences

- RunPod UTC wall-clock creation has one implementation.
- Existing injectable clocks and authorization timing semantics remain.
- Timestamp parsing/formatting and provider error translation stay in
  `runpod_time.py`.
- The ownership guard checks every current RunPod clock consumer.
