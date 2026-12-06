# ADR 0025: Reuse provider configuration within one capabilities response

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** Sites Worker provider capability projection.

## Context

`getExperimentCapabilities` parsed the Modal CPU and RunPod configurations to
determine provider readiness, then parsed them again while constructing the
workload detail entries in the same response. The functions are pure, but the
repeated reads duplicated validation and made one response depend on multiple
independent interpretations of the same request environment.

## Decision

Parse each provider configuration once in `getExperimentCapabilities`. Pass
those request-local snapshots to the workload-entry projection for fields such
as image identity. Keep the provider configuration owners responsible for
validation; the projection only combines already-normalized values.

## Consequences

- Route readiness and workload details use the same parsed configuration for
  each provider within one response.
- Configuration validation runs once per provider per capabilities request.
- The projection helper accepts explicit inputs rather than re-reading the
  environment for provider configuration.

## Revisit when

- Capability fields require a refreshable provider observation; such live
  evidence must remain separate from the static environment snapshot.
