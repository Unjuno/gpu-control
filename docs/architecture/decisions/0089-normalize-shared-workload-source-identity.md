# ADR 0089: normalize shared workload source identity

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The Kaggle training workload and Hugging Face evaluation workload consume the
same Orbitune repository at the same immutable commit. The registry repeated
that repository and commit in both workload entries and their adapter
manifests. Modal's provider adapter also carried a separately maintained
commit constant, and standalone Kaggle/Hugging Face payload templates
contained another source pin. These copies could drift even though they
describe one source identity.

The Worker and Modal runtime interfaces already consume expanded workload
records. Their shape is an established generated contract, not a second place
to author the source identity.

## Decision

Make `workloads/registry.json` own a `sources` map keyed by a stable source ID.
Workloads that use the same immutable source reference that ID. The registry
generator validates source IDs, repository syntax, full commit SHA syntax,
references, and redundant per-workload source fields, then expands the source
record into the existing Worker and Modal runtime representations.

The Modal adapter reads its Orbitune source constants from the generated
registry. Standalone Kaggle and ZeroGPU payload templates contain substitution
markers; the staging owner renders repository and/or commit values from that
same generated authority. Staging continues to reject any SHA that is not the
registered Orbitune commit and verifies that the checkout's exact Git HEAD
matches before copying files.

## Consequences

- One authored registry entry owns the shared repository and commit identity.
- Generated runtime records retain their existing field shape, so Worker,
  Modal, plan and persisted interfaces need no migration.
- Standalone provider payloads stay self-contained after staging while their
  source pin is rendered from the canonical registry.
- Distinct provider settings, artifact contracts, runtime policies and
  provider-resource identities remain workload-specific.
- Gateway deploy manifests remain a separately owned compatibility/runtime
  surface and are checked against the expanded canonical Sites workload
  authority.
