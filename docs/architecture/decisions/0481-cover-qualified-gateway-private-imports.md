# ADR 0481: Cover package-qualified Gateway private imports

- **Status:** accepted in source; exact-head CI passed on the source commit.
- **Date:** 2026-12-06
- **Scope:** Gateway architecture regression checks.

## Context

ADR 0480 prohibited importing underscore-prefixed names across Gateway
modules, but its static check only recognized relative `ImportFrom` nodes.
Package-qualified imports such as `from gpu_gateway.worker import _submit`
could therefore bypass the same boundary rule.

## Decision

Treat relative imports and absolute imports rooted at `gpu_gateway` as
intra-package imports for this guard. Reject their underscore-prefixed names,
while retaining the exact relative `_sites_provider_runtime` loader exception.
Add AST fixtures for both package-qualified forms and the intentional loader.

## Consequences

- The rule now applies regardless of the two common import spellings.
- Existing production code has no package-qualified private imports.
- This remains a static source check; it does not analyze dynamic imports or
  arbitrary runtime attribute lookup.
- No runtime behavior or provider path changes.
