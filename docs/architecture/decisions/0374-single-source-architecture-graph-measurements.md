# ADR 0374: Keep architecture graph measurements single-source

## Status

Accepted

## Context

`repository-map.md` repeated Python, Gateway, Modal, and Worker graph counts in
both the snapshot introduction and a later guarded-count list. The copies could
drift independently, and the Worker count was not checked against its current
static import graph. The snapshot also pointed to an older source commit than
the current measured code.

## Decision

Keep one graph-count table and source checkpoint in `repository-map.md`.
`tests/test_architecture_map_graph_counts.py` checks Python core, Gateway, and
Modal graphs against their source analyzers. The Sites Worker architecture
guard checks its reachable module and static edge counts against the same
table. Remove the duplicate prose count list.

## Consequences

- Every recorded graph count has one documentation owner and a source check.
- A module or import-edge change requires the table and source checkpoint to be
  refreshed before tests pass.
- The snapshot describes source imports only; it makes no claim about dynamic
  loading or hosted runtime state.
