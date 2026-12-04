# ADR 0092: give Colab run-owned resource identities one owner

## Status

Historical: implemented only in the retired Colab route; current scope is
governed by [ADR 0142](0142-authoritative-colab-retirement.md).

> No active Colab execution code or setup is supported by this repository.

## Context

The Colab lifecycle derived its runtime ID and session ID in two separate
functions with identical formatting. It also rebuilt complete runtime and
session resource names at several lifecycle transitions, while
`google_colab_mcp_contract.js` independently defined which names were valid.
These identities are part of idempotent create, recovery, ownership checking,
and cleanup, so a formatting drift can strand a provider resource or weaken
the run-to-resource binding.

## Decision

`google_colab_mcp_contract.js` owns the deterministic runtime ID, session ID,
runtime name, and session name derived from a server-owned run ID. The Colab
lifecycle calls these builders for create, recovery, validation, and cleanup.
The contract test verifies exact generated values and that the existing
provider validators accept those values. The Worker architecture check rejects
reintroducing local run-owned identity formatting in the lifecycle module.

## Consequences

- Provider resource naming and accepted resource syntax live at one boundary.
- Runtime and session IDs retain their existing values; persisted records need
  no migration and external behavior does not change.
- Lifecycle code remains responsible for owner/run/plan matching and for
  confirming that provider responses and cleanup refer to those exact names.
- Tests keep literal expected identities so they detect accidental format
  changes instead of deriving expectations from the implementation.
