# ADR 0029: Give RunPod evidence timestamps one implementation

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** Python RunPod pricing, occupancy, and reconciliation evidence.

## Context

RunPod evidence modules each parsed and formatted UTC timestamps. The logic was
nearly identical, but lived in separate pricing, occupancy, and reconciliation
modules. Differences in accepted input and error wording were implicit in each
copy, making it possible for the evidence contracts to drift.

## Decision

- `providers/runpod_time.py` owns UTC datetime validation, parsing, and `Z`
  formatting for RunPod evidence.
- Pricing, occupancy, and reconciliation modules provide their existing
  field-specific error messages and whitespace policy to that implementation.
- An AST architecture test requires direct ISO parsing and UTC `Z` formatting
  to remain in the owner module.

## Consequences

- RunPod evidence uses one UTC conversion implementation while preserving the
  callers' existing validation messages and input behavior.
- The shared owner depends on `RunPodV2Error`; provider modules may retain
  small named wrappers for their field-specific contract.
- The guard covers explicit `datetime.fromisoformat` and
  `isoformat().replace(..., "Z")` calls in `runpod_*.py` sources. It does not
  prove behavior for dynamic code or other provider families.

## Revisit when

- RunPod evidence adopts a new timestamp wire representation; or
- another provider family needs an independent contract rather than sharing
  these RunPod-specific validation semantics.
