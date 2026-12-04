# ADR 0133: keep provider behavior tests on the canonical runtime namespace

- **Status:** Historical; compatibility-shim decision superseded by ADR 0313
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

The provider implementation has one owner under the Sites provider runtime.
At the time of this decision, Gateway kept five legacy module paths as
compatibility aliases, while production callers already imported the canonical
private runtime namespace. A later repository-wide caller inventory found no
source, workflow, packaging, or documentation contract requiring those paths.

## Decision

- Kaggle and Hugging Face behavior suites import
  `gpu_gateway._provider_runtime` after its explicit Gateway loader.
- The historical compatibility test exercised the five legacy import paths.
- ADR 0313 removes the unreferenced compatibility modules and adds a guard
  against their reintroduction.
- Enforce this test ownership rule with an AST architecture check.

## Consequences

- Behavioral failures point directly to the Sites-owned implementation.
- Gateway image validation exercises only the canonical runtime namespace.
- No runtime module, import path, provider behavior, or image contents changed.

## Evidence

The focused provider/runtime/boundary suite passes (110 tests); the full
Gateway and package-boundary suite passes (639 passed, 26 skipped). Gateway CI
already includes the behavior and compatibility suites.
