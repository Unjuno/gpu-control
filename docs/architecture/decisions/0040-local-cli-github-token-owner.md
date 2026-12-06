# ADR 0040: Keep the optional local CLI GitHub token at the public-source boundary

**Status:** Accepted
**Date:** 2026-11-30

## Context

The local CLI accepts an optional `GITHUB_TOKEN` so public GitHub source
verification can make authenticated API requests and avoid the unauthenticated
rate limit. This token does not authorize private repositories, alter the
requested immutable commit, or bypass source validation. CI injects its token
only into the source-verification step.

## Decision

`src/gpu_control/source.py` is the sole reader of this local CLI setting.
`tests/test_configuration_ownership.py` enforces that owner across literal
environment access forms. `tests/test_workflow_security.py` separately keeps
the CI token scoped to source verification.

## Consequences

- Token handling remains inside the source-verification boundary.
- Any future use for another operation requires an explicit ownership and scope
  decision instead of adding an ad hoc environment read.
- This decision does not describe hosted Sites credentials, local policy-file
  inputs, or per-run workload environment variables; those remain separate
  inventory items.
