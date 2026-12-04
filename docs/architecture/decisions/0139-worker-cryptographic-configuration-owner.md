# ADR 0139: give worker cryptographic configuration one boundary

## Status

Accepted in PR #72; exact-head CI pending.

## Context

Gateway had several cryptographic deployment values with different security
roles. Ed25519 private keys were separated from general worker credentials in
A254. The RunPod account-scope HMAC key was still absent from the systemd
deployment template and, if placed in `worker-secrets.env`, would be injected
into both the normal Worker and its recovery Supervisor. The HMAC key is only
needed while the normal Worker reserves a new provider-account lease.

The deployment examples also omitted the cost-estimate ceiling and Modal app
name, obscuring the Gateway defaults that operators can change.

## Decision

Use one optional `/etc/gpu-control/worker-crypto.env` file for all Gateway
cryptographic values consumed only during normal Worker execution: candidate
receipt and provider-evidence Ed25519 private keys, plus the RunPod
account-scope HMAC key. Install it as `root:root` mode `0600`; load it only in
`gpu-control-worker.service`. Keep public trust maps and key IDs in
`gateway.env`. Keep provider API credentials and other credentials in their
existing files because recovery or provider operations may need them.

Document `GATEWAY_MAX_JOB_COST_USD=1` and `GATEWAY_MODAL_APP=gpu-control` in
`gateway.env.example`. The cost is a Gateway plan/estimate ceiling, not a
provider-side billing hard stop.

## Consequences

- The recovery Supervisor no longer receives the account-scope HMAC key.
- Deployment tests assert all three cryptographic settings are in
  `worker-crypto.env.example`, absent from `worker-secrets.env.example`, and
  the new environment file is loaded only by the normal Worker.
- Operators must install the HMAC key and signing keys in one protected file.
- Worker and Supervisor still share Docker socket authority; this is
  environment minimization, not a hard compromise boundary.
- The deployment example now makes the cost-estimate ceiling and Modal app
  default visible without exposing credentials.

## Validation

Focused Gateway deployment and configuration-ownership suites pass locally
(28 tests); full Gateway and package-boundary suites, compileall, and
`git diff --check` pass. Exact-head CI passes at `1102af9f`: CI
`46523596155`, Gateway `46523596108`, and Project bridge `46523596221`.
