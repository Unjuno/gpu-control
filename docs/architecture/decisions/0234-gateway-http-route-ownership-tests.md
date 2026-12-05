# ADR 0234: Give Gateway HTTP route ownership tests a focused module

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Gateway test organization

## Context

`gateway/tests/test_configuration_ownership.py` had grown to include
environment parsing and ownership, workload registry ownership, and HTTP route
composition assertions. The route tests verify a separate architectural
boundary: HTTP registration stays in dedicated routers and `app.py` composes
those routers without reimplementing their policies.

## Decision

Move the six HTTP route composition tests and their `_route_paths` helper into
`gateway/tests/test_http_route_ownership.py`. Keep configuration, environment,
and workload ownership tests in `test_configuration_ownership.py`. Include
both files in Gateway API contract CI. Keep the assertions unchanged and keep
the helper local to the contract that owns it.

## Consequences

Contributors can run route-composition checks independently from configuration
ownership checks. This is a test-only boundary; it does not change Gateway
routes, authorization, or deployment behavior.

## Verification

Both modules pass together under Gateway pytest. An independent security review
found no security-relevant changes. It identified an initially incorrect
workflow insertion into the Modal test job; that insertion was removed, and
the new file is included only in the Gateway job where its path resolves.
