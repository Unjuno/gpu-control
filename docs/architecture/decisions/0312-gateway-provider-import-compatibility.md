# ADR 0312: Keep Gateway provider compatibility imports at the boundary

## Status

Superseded by ADR 0313

The decision below is historical. A later repository-wide source, workflow,
packaging, and documentation inventory found no caller or published import
contract for these paths; ADR 0313 removes the aliases and prevents their
reintroduction.

## Context

Kaggle and Hugging Face provider implementations are owned by the Sites/Modal
provider runtime. Gateway production modules already import that canonical
runtime through `gpu_gateway._provider_runtime`. Five thin modules at the old
`gpu_gateway.*` paths remain to preserve imports by consumers outside this
checkout. Domain tests also used those old paths, making them internal
dependencies and obscuring which namespace owns the implementation.

## Decision

Gateway production code and domain tests use only
`gpu_gateway._provider_runtime`. Keep the five old import paths as compatibility
facades because external consumers cannot be enumerated from this repository.
One focused compatibility test verifies that each facade resolves to the same
canonical module object. Do not add domain behavior or new imports through the
facades.

## Consequences

- The canonical provider runtime is explicit in Gateway's internal imports.
- Compatibility behavior remains covered without making domain tests depend on
  the compatibility surface.
- Facade removal remains a separate decision requiring evidence that the
  external import contract can be retired.

## Validation

The existing Gateway provider-runtime, Kaggle, Hugging Face, registry, and
workload tests exercise canonical imports. The dedicated compatibility test
continues to exercise the legacy import contract.
