# ADR 0409: Share the provider run identity contract

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-05.

## Context

Kaggle and Hugging Face Space each constructed provider handles from the same
four owner-run claims: run ID, plan fingerprint, image digest, and exact integer
start time. Both clients independently checked the same field types and
reported the same incomplete-identity failure. Their provider resource IDs,
source revisions, request IDs, and runtime bounds remain different contracts.

## Decision

`provider_runtime.contracts.provider_run_identity` validates and returns the
four shared claims. Kaggle and Hugging Face handle constructors consume that
owner. Kaggle retains its 1–3600 second runtime contract; each provider retains
its own resource identity, source binding, and lifecycle behavior. A provider
runtime contract test checks both output shape and that both handle builders
call the shared validator.

## Consequences

- A provider handle cannot silently diverge in how it binds the owner run,
  plan fingerprint, image digest, or start timestamp.
- Provider-specific handle fields and operational limits remain independent.
- No provider protocol, persisted schema, credential, or runtime resource
  changes.

## Validation

Run the complete provider-runtime CI contract selection, including Kaggle and
Hugging Face backend tests, package/architecture guards, and Gateway runtime
compatibility tests. No provider calls or credentials are used.
