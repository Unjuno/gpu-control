# ADR 0114: guard Modal resource declarations

## Status

Accepted for the A231 architecture batch.

## Context

`provider_adapter.py` declares named Modal Secrets, Volumes, and Dicts and
attaches them to two different provider functions. A wrong Secret attachment,
volume mount, resource name, or create-if-missing flag can alter authorization,
retention, or durable idempotency. The configuration inventory listed these
resources, but the package contract only fixed the submission Dict name, so
source declarations and operational documentation could drift independently.

## Decision

Extend the Modal provider packaging contract to assert the exact provider
adapter resource set, creation flags, and Secret/Volume attachments for
`provider_submit_worker` and `provider_adapter_api`. Require every declared
provider adapter resource and creation flag to appear in
`configuration-ownership.md`. Keep MAP app resource ownership with
`map_training_configuration.py` and its app; do not move independent names
into a generic resource registry. Treat hosted existence, contents, and
retention as external facts requiring a separate read-only audit.

## Consequences

- Adding or renaming a provider resource requires updating its owner,
  attachment contract, and operational inventory together.
- Provider credentials cannot silently move to a different function, and
  persistent state cannot silently change mount or creation behavior.
- Passing source contracts does not prove the Modal account contains these
  resources or that configured retention is appropriate.
