# ADR 0154: RunPod GPU-count validation owner

**Status:** Accepted for the source candidate

## Context

REST v1 Pod normalization and the REST v2 catalog client independently
validated GPU counts as integers greater than zero. These are the same
provider invariant, but their error messages are part of different boundary
contracts.

## Decision

`runpod_contracts.require_positive_gpu_count` owns the bool-excluding positive
integer rule. Each API boundary supplies its existing error message. GPU
allocation limits and workload-specific GPU count policy remain separate.

## Consequences

Both provider API versions reject invalid counts through one implementation
without changing their public error wording. Architecture tests prevent either
consumer from restoring a duplicate inline validator.
