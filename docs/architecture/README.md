# Architecture index

This directory describes the source architecture, the shared authenticated
MCP product boundary, and the staged work needed to make ordinary agent
conversations a reliable front end for external compute.

## Current architecture and release references

- [Project status](../STATUS.md) is the current-state entry point. GitHub PR
  and deployment records remain authoritative for live review, CI, and hosted
  state; architecture documents link to them instead of copying volatile
  checkpoints.

- [Repository map](repository-map.md): module ownership, runtime/data flow,
  state authority, duplicated concepts, and measured complexity hotspots.
- [ADR 0067](decisions/0067-fixed-owner-training-wheel-download-environment.md):
  keep the owner-selected wheel-download subprocess independent of Modal's
  ambient environment while preserving Kaggle's separate allowlisted PATH.
- [ADR 0068](decisions/0068-provider-capability-read-model.md): compose the
  agent-facing provider capability from distinct catalog, budget, readiness
  and pricing-evidence authorities.
- [ADR 0069](decisions/0069-runpod-candidate-authorization-test-boundary.md):
  keep RunPod candidate lease/authorization contracts separate from provider
  cleanup integration tests.
- [ADR 0070](decisions/0070-authenticated-adapter-result-envelope.md): reject
  malformed authenticated adapter success envelopes before MCP normalization.
- [ADR 0071](decisions/0071-mcp-result-envelope-owner.md): share one Worker
  result-envelope contract between local normalization and delegated replies.
- [ADR 0072](decisions/0072-mcp-result-status-enum-owner.md): derive the
  advertised status enum from the result-envelope owner.
- [ADR 0073](decisions/0073-provider-adapter-plan-shape-owner.md) through
  [ADR 0076](decisions/0076-runpod-cleanup-receipt-owner.md): own the adapter
  plan shape, cross-runtime observation conformance cases, removal of an
  unused Modal provider payload, and RunPod cleanup receipt construction.
- [ADR 0109](decisions/0109-split-python-architecture-guards.md): split
  architecture tests by dependency, Gateway, provider, and core-contract
  ownership while preserving every test AST.
- [ADR 0121](decisions/0121-gateway-evidence-canonical-json-owner.md): candidate
  receipts and provider observations use the core canonical JSON encoder while
  retaining their own bounds and domain errors.
- [ADR 0122](decisions/0122-gateway-admission-selection-digest-owner.md): CPU
  admission and GPU selection share the core SHA-256 digest implementation.
- [ADR 0123](decisions/0123-dynamic-oauth-client-id-digest-owner.md): dynamic
  OAuth client IDs use the core digest while preserving their stable identifier.
- [ADR 0124](decisions/0124-paid-authorization-storage-canonical-json.md):
  paid-authorization persistence shares the core encoder with signature checks.
- [ADR 0125](decisions/0125-provider-challenge-canonical-json.md): provider
  challenge normalization and hashing share the core JSON encoder.
- [ADR 0120](decisions/0120-reconcile-provider-target-and-source-map.md): keep
  the selected four-provider product target distinct from legacy Colab source
  and separately stacked GitHub all-repository changes.
- [ADR 0001](decisions/0001-agent-centered-experiment-lifecycle.md): the
  proposed product and control-plane boundary for agent-operated experiments.
- [ADR 0002](decisions/0002-run-state-authority.md): which system owns each
  durable experiment fact across Sites, adapters and providers.
- [ADR 0003](decisions/0003-owner-training-profile-readiness.md): the
  Sites/adapter readiness parity check before preparing and reserving a run.
- [ADR 0004](decisions/0004-provider-budget-policy-authority.md): historical
  capability budget authority decision, superseded by ADR 0005.
- [ADR 0005](decisions/0005-shared-modal-compute-budget.md): one Sites-side
  Modal CPU/GPU compute reservation ceiling across routes.
- [ADR 0006](decisions/0006-chat-first-external-compute.md): natural-language
  agent use is the interface and external GPU routes must share one owner-bound
  lifecycle across compatible MCP clients.
- [ADR 0007](decisions/0007-github-installation-owner-proof.md): GitHub
  installation callbacks require one-time user authorization before an
  owner-bound source connection is trusted.
- [ADR 0008](decisions/0008-runpod-owner-selected-execution.md): the RunPod
  fixed canary is not an owner-selected execution route; retry, isolation,
  billing, and durable results must be proven before adding one.
- [ADR 0010](decisions/0010-colab-cli-owner-runner.md): superseded proposal
  for a local Colab CLI runner; retained as history and must not be revived.
- [ADR 0011](decisions/0011-hosted-colab-mcp-provider.md): integrate Google's
  hosted Colab API MCP through an owner-scoped Sites provider adapter.
- [ADR 0012](decisions/0012-mcp-oauth-multi-client.md): authenticate
  compatible external MCP clients to the same owner-scoped experiment ledger.
- [ADR 0013](decisions/0013-map-modal-account-evidence.md): bind current
  Modal account usage evidence to MAP training plans without treating the
  Sites reservation as a provider billing cap.
- [ADR 0014](decisions/0014-github-user-repository-scope.md): revalidate the
  owner's current GitHub identity and repository IDs before source discovery
  or read-token issuance.
- [ADR 0026](decisions/0026-python-provider-contract-error-owner.md) through
  [ADR 0045](decisions/0045-remove-duplicate-legacy-tiny-lm.md):
  Python provider contract ownership, Gateway boundaries, canonical codecs, the current
  release-status versus architecture-history documentation boundary, shared
  direct RunPod REST transport, static Worker graph integrity, and MAP image
  source identity, provider credential reader ownership, and Modal environment
  access syntax, the optional local CLI GitHub-token owner, and the RunPod
  completion-key and legacy local CPU environment boundaries, and the
  canonical-policy/package-resource relationship, the local Docker command
  environment, and retirement of the unreferenced legacy Tiny-LM copy.
- [ADR 0077](decisions/0077-mcp-tool-surface-test-owner.md): MCP discovery,
  scope visibility, compatibility aliases, and protocol-version tests have a
  focused contract owner separate from provider capability behavior.
- [ADR 0078](decisions/0078-gateway-canonical-provider-runtime-imports.md):
  Gateway internals import the Sites-owned provider runtime directly while
  preserving historical Gateway import shims for outside callers.
- [ADR 0079](decisions/0079-isolate-workload-payload-imports.md): workload
  payloads cannot import trusted control-plane packages; cross the boundary
  through bounded inputs and results.
- [ADR 0080](decisions/0080-provider-runtime-lifecycle-state-owner.md): the
  packaged provider runtime consumes generated observation states from the
  shared lifecycle contract.
- [Colab provider specification](google-colab-provider.md): OAuth, runtime,
  idempotency, quota, artifact and cleanup contracts for the integration.
- [Google Colab CLI guide](../GOOGLE_COLAB_CLI.md): what the official CLI can
  do in local/CI workflows, how it differs from GPU Control, and why chat use
  must go through the shared Sites lifecycle.
- [MCP client connection](../../sites/gpu-control-sites/MCP_CLIENTS.md):
  source-level OAuth client requirements, owner link, scopes and release gate.
- [Refactoring backlog](refactoring-backlog.md): ordered, evidence-linked
  architecture work with dependencies and acceptance conditions.
- [Refactoring progress](refactoring-progress.md): completed batches and
  remaining product/release acceptance, kept separate from the task pool.
- [Chat operations](chat-operations.md): registered workload lifecycle and
  provider contract.
- [Selected-repository experiments](chatgpt-selected-repository-experiments.md):
  owner-selected GitHub source and constrained custom training lane.
- [Sites provider control plane](sites-four-provider-control-plane.md):
  fixed-workload provider topology and Colab's shared-lifecycle integration.

The active source candidate, review/CI state, deployment provenance, and latest
provider observations are maintained in [Project status](../STATUS.md). Do not
duplicate those changing facts in architecture pages. The repository's
activation state is owned by `policies/repository-state.yaml`; a source
implementation, green CI, or historical live canary does not change that
policy.

## Evidence convention

Every architecture statement about runtime availability must identify whether
it describes checked-in source, merged main, deployed Site, provider account,
or a completed end-to-end run. Historical acceptance records remain immutable
evidence for their exact date, revision, configuration, and workload only.
