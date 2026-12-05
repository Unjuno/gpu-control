# ADR 0449: Bind the repository map to a current source snapshot

The repository map's graph counts were current under their structural guards,
but its provenance pointed to an older source tree and its Sites composition
root line count no longer matched that tree. Refresh the graph and module-size
snapshot to the exact PR #74 source candidate, retaining graph counts that the
Python and Worker architecture scanners reproduce. Snapshot provenance is not
deployment evidence. No runtime behavior changes.
