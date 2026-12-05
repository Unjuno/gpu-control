# ADR 0131: give Gateway local owner authentication tests an explicit owner

- **Status:** Implemented in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

The test file `test_local_oauth_limits.py` contained only owner password-login
abuse-limit scenarios. Its module and CI label implied the cases belonged to
the OAuth protocol even after the implementation moved to `LocalOwnerAuth`.
Those tests also patched the clock through `local_oauth`, relying on Python's
shared `time` module object rather than naming the behavior owner.

## Decision

Move the source/global login-limit tests to `test_local_owner_auth.py`, name
them for owner authentication, remove imports left from the former mixed
suite, and patch the owner-auth clock directly. Keep DCR, PKCE, grant rotation,
and revocation tests with OAuth; integrated login-to-OAuth journeys remain
integration contracts. Update Gateway CI to invoke the renamed test module.

## Consequences

- A maintainer can locate password/session abuse coverage from the owning
  feature without reading unrelated OAuth test imports.
- Gateway CI still runs both owner-auth and OAuth lifecycle contracts.
- No production code, runtime behavior, provider state, or persisted data
  changes in this batch.

## Evidence

The focused owner-auth/OAuth suites pass (11 tests); compileall and
`git diff --check` pass. The Gateway CI workflow explicitly selects the renamed
module, and its exact-head run remains part of the PR acceptance gate.
