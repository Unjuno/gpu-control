# ADR 0214: Share the Gateway one-hour runtime field limits

Status: accepted

## Context

The Gateway service prepare input, ChatGPT-facing prepare input, and registered
workload configuration independently declared the same 1–3600 second field
range. Persisted `PlanV2` intentionally accepts a separate 24-hour maximum for
owner-selected training plans.

## Decision

`gpu_gateway.experiment_input_fields` owns the 1–3600 second bound used by the
three short-run request/configuration fields. Their defaults and responsibilities
remain caller-owned. `PlanV2.runtime_seconds` retains its distinct bound.

## Consequences

- The three Gateway fields cannot drift on accepted runtime bounds.
- Existing defaults and valid values are unchanged.
- Tests assert the schemas and reject values outside the common range.
- The 24-hour persisted-plan contract remains separate.
