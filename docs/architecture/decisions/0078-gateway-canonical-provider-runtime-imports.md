# ADR 0078: Keep Gateway consumers on canonical provider-runtime imports

## Status

Superseded by ADR 0313. The canonical namespace decision remains; unreferenced top-level aliases were removed after a repository-wide caller and contract inventory.

Accepted

## Context

Kaggle and Hugging Face provider implementations are owned by the packaged
Sites provider runtime. Gateway registry, inventory, and worker code imported
them through historical `gpu_gateway.*` module paths which alias the canonical
module objects. Those paths obscured implementation ownership for internal
consumers, even though no duplicate provider implementation remained.

## Decision

Gateway production consumers import provider implementations from
`gpu_gateway._provider_runtime.*` after loading the packaged runtime through
`_sites_provider_runtime`. Keep the five historical import paths as
identity-preserving compatibility shims because external callers are not
observable from this repository. Tests enforce both the shim identity and the
canonical namespace for production imports.

## Consequences

- Internal dependency direction points directly at the implementation owner.
- External legacy imports keep resolving to the same module objects.
- This does not retire the legacy Gateway service or establish that an external
  caller still exists; that remains a separate A4 decision.
