# ADR 0191: Inventory Gateway deployment environment templates

- **Status:** accepted
- **Date:** 2026-12-02
- **Scope:** checked-in `gateway/deploy/*.env.example` source files

## Context

Gateway process-environment reads had ownership checks, but the checked-in
deployment examples were not covered by an exact inventory. A stale or
misspelled example could therefore diverge from the Settings factory and
other explicit configuration owners without failing the source contract.

## Decision

The Gateway configuration-ownership test records the exact deployment-template
file set and exact variable names shown in each file. It verifies that those
names belong to one of the known source owners: Gateway Settings, the workload
registry, local CPU policy, artifact-capacity tooling, or the Modal SDK's
credential reader. It also requires every Gateway Settings environment name to
appear in a template or in an explicit exclusion. The same completeness check
covers registry, local CPU policy, artifact-capacity, and Modal SDK environment
names. Exclusions include the legacy `DATABASE_URL` alias, the legacy single
candidate-receipt key ID, inline `GATEWAY_WORKLOADS_JSON` (deployments use the
file path), and paid/credit authorization settings deliberately rejected as
unintegrated. `GATEWAY_RUNPOD_FACTORY` lives in a separate worker-provider
template loaded only by the worker and recovery supervisor; it selects an
executable adapter import path and must not reach the API or migration units.
The deprecated empty `worker.env.example` remains explicitly represented until
its deployment contract is resolved.

The parser rejects malformed or duplicate assignment names. For credential
identifiers and secret-bearing settings, it permits only empty values and documented
placeholders; assertion messages identify the file and setting but never echo
the value. The test does not query hosting platforms or provider accounts.

## Consequences

- Adding, removing, renaming, or moving a deployment variable requires an
  intentional update to the checked-in contract.
- Changing a value in an example cannot introduce an apparent credential.
- Runtime Settings ownership and deployment-template coverage remain separate
  checks because they govern different source boundaries.
- This closes only the Gateway deployment-template source slice of A11. Hosted
  settings, secret grants, and deployed revisions remain unverified.
