# ADR 0244: Give provider-adapter run responses their own state vocabulary

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Sites Worker persistence boundary

## Context

The Worker persists responses from adapter submit and lifecycle calls through
one boundary. The public run-state vocabulary also includes `prepared` and
`expired`, which are not valid persisted adapter run states. However, adapter
submit/recovery responses legitimately use `queued` and `uncertain`, in
addition to the narrower states emitted by provider observation.

## Decision

Define `provider_adapter_run_states` in the generated lifecycle contract as
`queued`, `uncertain`, and all provider observation states. Validate persisted
adapter responses against it. Keep the narrower `provider_observation_states`
for raw provider observations and the public run-state vocabulary for public
response and legacy-envelope projection. Reject plan/projection-only states
such as `prepared` and `expired` at the adapter-response persistence boundary.

## Consequences

Malformed or incorrectly layered adapter responses fail closed before being
stored, while submit/recovery states remain accepted. Public-state projection
remains separate. No public state, D1 schema, or valid provider behavior
changes.

## Verification

Generated Worker/Modal lifecycle bindings include the adapter-run state set.
Worker tests reject `prepared` and `expired`, accept the legitimate queued
submit response, and the shared observation suite still tests raw provider
states independently. Focused and full offline provider-runtime tests pass; no
provider was called.
