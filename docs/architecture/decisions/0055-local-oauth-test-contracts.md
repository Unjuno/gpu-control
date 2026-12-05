# ADR 0055: Partition local OAuth tests by contract

**Status:** Accepted
**Date:** 2026-11-30

## Context

`test_local_oauth.py` mixed PKCE authorization and login, refresh-token rotation,
dynamic client registration, and abuse-limit persistence in an 623-line module.
The Gateway API contract CI selection did not invoke it.

## Decision

Keep authorization/login tests in the existing module and move refresh/revocation,
client registration, and source/global limits into dedicated modules. Keep the
PKCE challenge builder in one test-support module; do not import sibling test
modules. Add all four suites to the dependency-installed Gateway API job.

## Consequences

- OAuth changes have a contract-focused test entry point.
- All 11 original test functions and their assertions are preserved.
- Gateway CI now checks the previously omitted local OAuth lifecycle.
