# ADR 0065: Isolate delegated adapter authentication

**Status:** Accepted  
**Date:** 2026-11-30

## Context

`provider_adapter.py` was both the Modal/FastAPI composition root and the
implementation owner for the authenticated Sites-to-Modal delegation
envelope. Its HMAC key parsing, canonical JSON checks, owner/tool/time checks,
and replay claim had no direct unit contract. That made a security-critical
boundary harder to understand and verify independently of Modal application
setup.

## Decision

`provider_adapter_auth.py` owns the complete bounded delegation-authentication
operation. It receives the request bytes, signature, expected tool, replay
store, and optional environment/time sources; it returns only the authenticated
owner, tool and arguments. `provider_adapter.py` remains the Modal/FastAPI
composition root and delegates verification to this module. The adapter
environment ownership map assigns the two HMAC key reads to the auth module.

Preserve the existing canonical JSON bytes, HMAC-SHA256 input, public error
categories, size/time limits, owner/tool checks, and atomic nonce claim. Require
an actual integer for protocol version 1 so Python's `True == 1` behavior does
not accept a boolean version. The exact request remains unchanged.

## Consequences

- The delegated-auth security boundary can be tested without initializing a
  Modal App, FastAPI service, or external provider.
- The composition root no longer mixes HTTP/provider wiring with HMAC policy.
- CI runs the auth contract under both the Python 3.12 Modal contract job and
  the provider/Gateway contract workflow.
- Production secrets and replay storage stay injected from the same Modal app;
  this refactor does not alter account state or deployment.
