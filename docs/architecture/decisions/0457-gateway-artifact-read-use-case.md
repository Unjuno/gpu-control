# ADR 0457: Give Gateway artifact retrieval a use-case owner

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment API maintainers

## Context

The ChatGPT experiment dispatcher owned artifact input validation, owner
authorization, run and cleanup readiness, manifest lookup, expiry handling,
verified range retrieval, and the public response projection. These rules form
one security-sensitive read path, separate from tool-name dispatch and the
status/result/cancel tool use cases.

## Decision

`experiment_artifact_api.read_experiment_artifact` owns the complete artifact
read use case. It validates the request, requires the existing read scope,
loads the run through the owner-scoped service, requires a terminal run and
settled cleanup, locates the requested unexpired manifest, and reads a bounded
chunk while verifying its expected SHA-256 and size. The general
`experiment_api.invoke` retains the public tool name and delegates to the
artifact owner.

An architecture contract keeps artifact-specific input, storage, and cleanup
rules out of the dispatcher. Public response fields and error behavior remain
covered by existing API-contract tests.

## Consequences

- Owner, cleanup, manifest, expiry, integrity, range, and projection rules are
  reviewed as one cohesive path.
- Artifact read scope, storage policy, MCP tool name, and response contract are
  unchanged.
- The Gateway graph gains one cohesive module without changing provider or
  execution behavior.
