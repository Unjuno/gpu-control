# ADR 0342: Give Modal import-graph tests a domain owner

## Status

Accepted for the isolated A548 refactoring batch.

## Context

`test_architecture_graph.py` implemented the Modal adapter import-graph builder,
but its acyclicity and dynamic-import contracts lived in the unrelated
provider-packaging test module. That module imported a helper from another
test module, while the graph module itself contained no tests. The ownership
direction obscured where graph behavior should be changed and reviewed.

## Decision

- Keep graph construction and graph-specific tests in
  `test_architecture_graph.py`.
- Move the acyclicity verifier and its real-graph, cycle-diagnostic, and
  dynamic-import cases out of `test_provider_adapter_packaging.py`.
- Register the graph suite explicitly in the provider/Gateway CI invocation.
- Make the packaging suite assert that its own packaging tests and the separate
  graph suite remain present in CI.
- Preserve the graph algorithm and behavioral assertions.

## Consequences

Import-graph ownership and coverage are discoverable in one focused test
module. Packaging tests no longer import test helpers from a separate suite.
No production imports, provider behavior, or runtime graph rules change.
