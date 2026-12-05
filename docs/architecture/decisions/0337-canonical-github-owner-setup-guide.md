# ADR 0337: Keep one canonical GitHub owner setup guide

- **Status:** accepted
- **Date:** 2026-12-05
- **Scope:** GitHub App owner connection documentation for the ChatGPT Sites MCP.

## Context

The Sites README duplicated GitHub App installation scope, owner OAuth,
credential-storage, and migration instructions already maintained in
`docs/CHATGPT_SETUP.md`. The copy described selected-only installation, said
the linked-user token was discarded, and claimed a forward migration invalidated
installation bindings. The source candidate supports All or selected repository
coverage, encrypts the linked-user token at rest, and migration `0050` preserves
installation bindings while moving token storage to the owner identity. The
duplicated instructions had drifted and could mislead the owner during setup.

## Decision

- `docs/CHATGPT_SETUP.md#connecting-owner-repositories-on-github` is the
  canonical owner-facing procedure for installation scope, authorization,
  server settings, migration behavior, and use from a compatible MCP client.
- Component READMEs may summarize security properties and lifecycle boundaries,
  but link to the canonical guide instead of copying step-by-step setup details.
- Project Status remains the authority for current deployment and migration
  evidence; source documentation does not imply that a connection is live.
- The Site README contract test rejects the known stale instructions and
  requires the canonical guide link.

## Consequences

Connection instructions have one maintained source, while the Site README still
explains the key access boundary and points operators to current release state.
Changes to setup steps should update the canonical guide and keep the reference
test green.

## Validation

The GitHub setup-guide ownership test checks the README link and rejects the
stale selected-only, discarded-token, and migration descriptions. No runtime,
credential, migration, provider, or deployment behavior changes.
