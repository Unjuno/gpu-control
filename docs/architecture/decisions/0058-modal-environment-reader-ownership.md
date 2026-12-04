# ADR 0058: Guard statically named Modal environment readers

**Status:** Accepted  
**Date:** 2026-11-30

## Context

The Modal configuration ownership test enforced exact readers for selected
deployment and credential keys, but did not fail when a runtime module added a
new literal environment key outside that selected list. Run-scoped sandbox
inputs and provider workload environment settings were therefore absent from
the executable ownership inventory.

## Decision

Extend `SETTING_OWNERS` to record the exact runtime module path or paths for
every statically named environment read in the Modal Python tree. The AST
scanner discovers literal keys independently from the owner registry and
compares observed readers to the declared readers. It covers `get`, `getenv`,
`pop`, `setdefault`, literal subscripts, membership checks, and imported or
assigned aliases of `os`/`os.environ`. Keep the Kaggle token's intentional
adapter-read and isolated-subprocess projection as a two-reader contract.

Treat dynamic environment keys and `os.environ.items()` projections as separate
boundaries. The latter use explicit allowlists and have their own workload
environment documentation; this AST guard does not claim to verify their data
flow or child-process contents. Environment values and hosted Secret state are
not read by the inventory test.

## Consequences

- Adding a statically named environment read requires an explicit owner and
  fails Modal configuration CI until declared.
- Existing configuration readers retain their behavior; this change only
  strengthens the source ownership contract.
- Deployment resource declarations and dynamic projections remain follow-up
  inventory work under A11.
