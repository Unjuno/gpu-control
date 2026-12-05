# ADR 0399: Share the Gateway AST test source loader

## Status

Accepted

## Context

Two Gateway architecture test modules independently resolved the same
`gpu_gateway` source directory and parsed named files into ASTs. The identical
loader could drift while testing adjacent source ownership boundaries.

## Decision

`gateway_architecture_test_support.gateway_module_tree` owns path resolution
and AST parsing for Gateway architecture tests. Both consumers import it. The
Gateway test-structure contract requires the single helper owner, verifies
these imports, and rejects local `_tree` copies.

## Consequences

- Gateway AST source tests resolve files through one test-only path owner.
- Assertions and runtime modules are unchanged.
- The loader is scoped to architecture tests; it is not a production source
  access abstraction.
