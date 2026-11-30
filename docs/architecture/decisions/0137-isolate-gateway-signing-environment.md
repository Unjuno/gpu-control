# ADR 0137: isolate Gateway signing keys to the worker environment

## Status

Superseded by ADR 0139 in PR #72.

## Context

Candidate-receipt signing keys were configured in `worker-secrets.env`, which
is loaded by both the normal worker and its recovery supervisor. Provider-
evidence private keys had a separate file, but still shared the worker's
general-purpose secret configuration path. Only the normal worker needs these
private keys to produce signed evidence and receipts.

## Decision

Keep both signing-key pairs in a dedicated optional root-owned file loaded
only by `gpu-control-worker.service`; ADR 0139 broadens and names this
`worker-crypto.env` because the RunPod account-scope HMAC key belongs to the
same process trust boundary. Keep public trust maps in `gateway.env`, with the
existing distinct key IDs and trust purposes. Keep provider-evidence switches
and provider credentials in `provider-evidence.env`; keep unrelated worker
credentials in `worker-secrets.env`.

This reduces routine environment exposure, but is not a hard runtime
compromise boundary: the worker and recovery supervisor share the Docker
socket group, which is host-root-equivalent. A hard boundary requires distinct
host identities or a restricted cleanup broker and is out of scope for this
batch.

## Consequences

- A worker signing key is not injected into the recovery supervisor process.
- Signing key parsing and validation remain owned by `key_config.py` and
  `Settings`; this decision only assigns deployment-file ownership.
- Deployment-unit tests enforce the file-loading and example-file boundaries.
- Operators must move existing signing key values into the worker-only crypto
  file during deployment. No production host configuration is changed by this
  source PR.

## Validation

Focused deployment-unit and configuration ownership tests pass locally. Full
Gateway and package-boundary suites pass. Hosted systemd analysis and exact-head
CI remain pending.
