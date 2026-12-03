# ADR 0174: guard architecture-map graph counts

## Status

Accepted

## Context

The repository map records module and static-import counts for the reusable
Python core, Gateway, Modal adapter/runtime, and Sites Worker. Those counts
were measured at a historical head and drifted as modules and imports changed.
The source graph checks still passed, so documentation could silently stop
describing the current candidate.

## Decision

Keep the graph counts as a dated, commit-bound snapshot in the repository map,
and add CI checks that compare the snapshot to the same static graphs guarded
by the Python and Worker architecture suites. The Modal graph builder moves
to the shared architecture test support so its existing cycle test and the
snapshot check use the same parser.

## Consequences

- A graph change requires refreshing the documented snapshot in the same
  change; CI reports the mismatch otherwise.
- The guard covers the measured static graph only. It does not imply that
  dynamic imports, RPC/data flow, hosted deployment, or provider behavior are
  represented.
- Existing graph semantics remain unchanged; only ownership of the Modal
  graph builder and the map's freshness check change.
