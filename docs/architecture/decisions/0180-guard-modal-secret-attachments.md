# ADR 0180: Guard Modal Secret attachments

**Status:** Accepted; source implemented
**Date:** 2026-12-01

## Context

The Modal Provider Adapter has two named Secrets: provider credentials and the
Sites-to-adapter signing key. The resource-name ownership tests verify where
Secrets are declared and which constants identify them, but did not constrain
which deployed Modal functions attach them. A new function could therefore
inherit both credential sets without changing the resource inventory.

## Decision

Extend the Modal AST ownership contract to enumerate every `app.function`
`secrets=` attachment across non-test Python modules. The only permitted
consumers are `provider_submit_worker` and `provider_adapter_api` in
`provider_adapter.py`, each using the existing two Secret objects.

## Consequences

- Adding a secret-bearing Modal function requires explicit architecture review
  and an updated attachment contract.
- The check covers checked-in source, not which resources are attached to a
  currently deployed hosted function.
- Secret values and provider credentials remain unread and unchanged.
