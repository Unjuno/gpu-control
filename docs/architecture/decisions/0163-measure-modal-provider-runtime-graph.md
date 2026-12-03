# ADR 0163: include the Modal provider runtime in graph snapshots

**Status:** Accepted for the source candidate

## Context

The repository map reported Python core, Gateway, and Sites Worker dependency
graphs, while the Modal adapter packaging contract independently checked its
adapter/provider-runtime import graph for cycles. The architecture snapshot
therefore omitted one substantial executable subsystem and made cross-layer
structural change harder to assess.

## Decision

Record the Modal adapter plus Sites-owned provider-runtime module and explicit
internal import-edge counts beside the existing three graph measurements.
Continue using the existing acyclicity contract as the invariant; counts are
descriptive evidence, not thresholds. State that static imports do not include
dynamic external dependencies, RPC, or data-flow edges.

## Consequences

The architecture map now covers all four guarded runtime graphs and includes a
reproduction command for the Modal measurement. Future source changes can be
compared by exact commit without mistaking a module-count change for a quality
regression.
