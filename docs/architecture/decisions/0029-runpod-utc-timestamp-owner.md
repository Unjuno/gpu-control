# ADR 0029: Give RunPod evidence timestamps one implementation

- **Status:** implemented in source via PR #72; low-level codec ownership was
  generalized by [ADR 0031](0031-python-utc-timestamp-codec.md).
- **Date:** 2026-11-29
- **Scope:** Python RunPod pricing, occupancy, and reconciliation evidence.

## Context

RunPod evidence modules each parsed and formatted UTC timestamps. The logic was
nearly identical, but lived in separate pricing, occupancy, and reconciliation
modules. Differences in accepted input and error wording were implicit in each
copy, making it possible for the evidence contracts to drift.

## Decision

- `providers/runpod_time.py` owns RunPod-specific timestamp error and
  whitespace policy translation; the shared codec is
  `gpu_control.utc_timestamp`.
- Pricing, occupancy, and reconciliation modules provide their existing
  field-specific error messages and whitespace policy to that implementation.
- The original RunPod-only AST guard was broadened by ADR 0031 to protect the
  shared Python core/Gateway timestamp codec.

## Consequences

- RunPod evidence uses the shared UTC codec while preserving provider-specific
  validation messages and caller input behavior.
- The RunPod adapter depends on `RunPodV2Error`; provider modules may retain
  small named wrappers for their field-specific contract.
- The expanded guard's scope and limits are recorded in ADR 0031.

## Revisit when

- RunPod evidence adopts a new timestamp wire representation; or
- RunPod adopts a timestamp contract that cannot use the shared low-level
  codec while preserving its own boundary semantics.
