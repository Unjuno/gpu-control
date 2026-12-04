# ADR 0133: keep provider behavior tests on the canonical runtime namespace

- **Status:** Implemented in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

The provider implementation has one owner under the Sites provider runtime.
Gateway keeps five legacy module paths as compatibility aliases, while its
production callers already import the canonical private runtime namespace.
Several behavior suites still imported through the aliases, obscuring the
implementation owner and making compatibility appear necessary for ordinary
Gateway tests. The external caller inventory remains unknown, so deleting the
aliases is not yet justified.

## Decision

- Kaggle and Hugging Face behavior suites import
  `gpu_gateway._provider_runtime` after its explicit Gateway loader.
- Only `test_provider_runtime_compat.py` exercises the five legacy import
  paths, verifies each aliases the exact canonical module, and checks all five
  load from the Gateway image layout.
- Keep the compatibility modules until the legacy Gateway/external-caller
  decision in A4 establishes whether those import paths can be retired.
- Enforce this test ownership rule with an AST architecture check.

## Consequences

- Behavioral failures point directly to the Sites-owned implementation.
- Compatibility coverage stays explicit and independently understandable.
- No runtime module, import path, provider behavior, or image contents changed.

## Evidence

The focused provider/runtime/boundary suite passes (110 tests); the full
Gateway and package-boundary suite passes (639 passed, 26 skipped). Gateway CI
already includes the behavior and compatibility suites.
