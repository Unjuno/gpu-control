# ADR 0023: Make RunPod transport selection part of its configuration authority

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** Sites Worker RunPod configuration, capabilities and provider client.

## Context

`runpod_configuration.js` used the relay flag to decide whether an adapter was
configured, but returned a direct profile when a valid RunPod API key existed
and the selected relay was unavailable. `runpod_provider.js` then interpreted
the same flag again and rejected the client with a relay-specific error. This
made the capability projection report the provider as configured while the
selected transport could not be constructed.

## Decision

1. `inspectRunpodConfiguration(env)` owns interpretation of the direct-versus-
   relay selector, adapter readiness, and the pinned RunPod profile. It returns
   one immutable `{ configuration, blocker }` outcome without exposing secrets.
2. An explicit relay selection is authoritative. Missing or invalid adapter
   configuration blocks readiness even when a direct RunPod key is present;
   there is no implicit fallback to direct transport.
3. Capability projection and `RunpodV2Client` consume the parsed outcome.
   The client preserves existing `RUNPOD_RELAY_NOT_CONFIGURED` and
   `RUNPOD_RELAY_INVALID` errors. `readRunpodConfiguration` remains as a
   focused projection for plan and lifecycle code that needs only the
   validated profile. The former `runpodConfigured` boolean wrapper was
   removed after its production callers migrated to the parsed result.
4. The Worker architecture guard confines the relay selector to this module.

## Consequences

- Capability readiness agrees with the actual transport selected for a run.
- Operators can keep a direct key present without it silently overriding an
  explicit relay choice.
- Existing plan/lifecycle imports and public error codes remain stable.
- There is one readiness representation for capability and client decisions;
  callers needing the full outcome do not re-wrap it as a boolean.

## Revisit when

- RunPod supports an intentionally configured automatic transport fallback;
  that behavior must be an explicit policy and surfaced in capability state.
