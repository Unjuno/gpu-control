# ADR 0212: Share Gateway workload field bounds

Status: accepted

## Context

Gateway prepare inputs, list filters, and persisted plan contracts repeated the
same workload string length bounds. These fields all carry a Gateway workload
key, while optionality and requiredness belong to their individual API models.

## Decision

`gpu_gateway.experiment_input_fields` owns the workload minimum and maximum
length values. Prepare, list, and plan schemas consume those values without
merging their models or changing field defaults and optionality.

## Consequences

- All Gateway workload fields expose the same length bounds.
- Each consumer keeps its own schema shape and validation context.
- A schema test guards the four consumers against drift.
