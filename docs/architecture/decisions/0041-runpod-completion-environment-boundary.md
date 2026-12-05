# ADR 0041: Keep RunPod completion material outside the user GPU process

**Status:** Accepted
**Date:** 2026-11-30

## Context

The fixed RunPod canary uses a root-owned signer to authenticate its result.
The signer needs a short-lived HMAC key and execution identity, but the GPU
probe must not receive signing material or unrelated inherited credentials.
The serverless handler also receives immutable source/image identity from the
registered endpoint and must bind each invocation to those values.

## Decision

- The serverless handler validates the input against the endpoint's baked
  `GPU_CONTROL_SOURCE_SHA` and `GPU_CONTROL_IMAGE_DIGEST` before launching the
  fixed wrapper.
- Its wrapper environment is explicitly projected. The HMAC key, key ID,
  source SHA, image digest, and execution name reach only the root-owned signer;
  the plan fingerprint and nonce are command-line arguments.
- The signer removes the HMAC key and key ID from its process environment and
  starts the unprivileged GPU probe with only `PATH`, `PYTHONUNBUFFERED`, and
  `PYTHONDONTWRITEBYTECODE`.
- Focused tests enforce exact key sets for both child-process boundaries.

## Consequences

- Adding a value to either process environment requires an explicit contract
  change and updates to the boundary tests.
- The probe cannot use provider credentials or arbitrary inherited environment
  values.
- This is source-level evidence for the wrapper boundary; it does not attest
  the RunPod host, container administrator, or hosted endpoint configuration.
