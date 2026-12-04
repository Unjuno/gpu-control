# ADR 0192: Remove the deprecated empty worker environment template

- **Status:** accepted
- **Date:** 2026-12-02
- **Supersedes:** ADR 0191's temporary inclusion of `worker.env.example`
- **Scope:** checked-in Gateway deployment examples

## Context

`gateway/deploy/worker.env.example` contained only a deprecation notice. It
declared no environment variables, was not loaded by any current systemd unit,
and was not referenced by current setup or operations documentation. The
supported deployment uses process-scoped templates, including the separate
worker credentials, provider selection, evidence, cryptographic, and database
files. Keeping the empty template in the deployment inventory implied a
compatibility obligation without a current caller or configuration contract.

## Decision

Delete `gateway/deploy/worker.env.example`. The exact template file-set check
rejects its reintroduction. Retain historical migration notes and records that
describe older single-file deployments; they document prior state and are not
current install instructions.

## Consequences

- Operators use the current per-process templates under `gateway/deploy/`.
- No environment value, installed host file, credential, or running service is
  changed by this source deletion.
- The deletion does not retire the Legacy Gateway API or its systemd contract;
  that decision remains open under A4 because external consumers are unknown.
