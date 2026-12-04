# ADR 0152: Defer legacy Gateway retirement until callers and resources are reconciled

- **Status:** accepted for the PR #81 source candidate.
- **Date:** 2026-12-01
- **Scope:** legacy Python Gateway service, deployment templates, and compatibility imports.

## Context

Sites is the intended ChatGPT product boundary, and the FastAPI/PostgreSQL
Gateway is not an intended production dependency. That product decision does not
prove the Gateway has no callers or deployed resources. The repository still
contains explicit CI contracts, Docker and Compose entrypoints, systemd units,
an optional scheduled Modal worker, and Python compatibility imports used by
provider and package-boundary tests. The current Modal workspace and external
operators were not inspected during this source audit.

## Decision

1. Keep Sites as the only intended ChatGPT-facing control plane. Do not add
   Gateway, PostgreSQL, Railway, Vercel, or Neon as a required Sites runtime.
2. Do not remove the Gateway package, compatibility imports, deployment
   templates, or optional Modal worker as presumed dead code.
3. Before retiring a Gateway entrypoint, identify its in-repository callers,
   inspect the relevant external resource state through an authorized
   read-only path, and migrate or explicitly archive each caller and contract.
4. Preserve provider-runtime compatibility imports only while their concrete
   tests or callers require them; evaluate these separately from service
   retirement.

## Consequences

The source architecture remains Sites-first without falsely claiming that all
legacy operations have been removed. Gateway retirement remains an explicit
backlog item. This ADR authorizes no deployment, credential, provider, or
resource changes.

## Revisit when

The Modal worker and any external Gateway deployments have been inventoried,
all remaining callers have a migration or archival record, and their contracts
can be removed without breaking supported workflows.
