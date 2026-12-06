# Architecture index

This directory describes the source architecture, the shared authenticated
MCP product boundary, and the staged work needed to make ordinary agent
conversations a reliable front end for external compute.

## Authority order

- `policies/repository-state.yaml` owns activation mode and exact execution
  exceptions.
- [Project status](../STATUS.md) owns changing branch, review, CI, deployment,
  provider, and acceptance evidence.
- [Architecture backlog](refactoring-backlog.md) owns current architecture
  work; [repository map](repository-map.md) owns source/module boundaries.
- Dated plans and original proposals under `docs/specs/` and
  `docs/superpowers/plans/` preserve historical intent and evidence. They do
  not override the current policy, backlog, source map, or release status.

## Current architecture and release references

- [ADR 0500](decisions/0500-remove-shadowed-runpod-lease-method.md): remove
  the duplicate RunPod pre-submission completion definition.
- [ADR 0499](decisions/0499-split-project-check-test-owners.md): split
  Project Checks behavioral and architecture tests by responsibility.
- [ADR 0498](decisions/0498-bind-project-check-run-identity-at-admission.md): carry validated Project Checks run identity from admission through receipt creation.
- [ADR 0497](decisions/0497-split-runpod-fixture-ownership-guards.md): separate RunPod implementation-boundary checks from test-fixture ownership checks.
- [ADR 0496](decisions/0496-split-gateway-architecture-test-owners.md): split Gateway worker lifecycle, contract ownership and private API guards into focused suites.
- [ADR 0495](decisions/0495-remove-inert-project-checks-provider-gate.md): remove an unused pseudo-gate and enforce provider isolation at the import boundary.
- [ADR 0494](decisions/0494-keep-recent-architecture-decisions-indexed.md): keep the twelve newest decisions discoverable from the architecture index.
- [ADR 0493](decisions/0493-guard-project-checks-module-graph.md): measure and guard the Project Checks runtime dependency graph.
- [ADR 0492](decisions/0492-isolate-project-check-execution-workflow.md): give execute-mode orchestration and bounded report persistence one owner.
- [ADR 0491](decisions/0491-isolate-project-check-publication.md): isolate sanitized public comment publication.
- [ADR 0490](decisions/0490-isolate-project-check-container-execution.md): isolate trusted Project Checks container execution.
- [ADR 0489](decisions/0489-isolate-project-check-command-admission.md): give issue-command parsing and owner admission one owner.
- [ADR 0488](decisions/0488-isolate-project-check-source-staging.md): isolate immutable registered-source staging.
- [ADR 0487](decisions/0487-isolate-project-check-github-transport.md): isolate bounded fixed-origin GitHub transport and JSON decoding.
- [ADR 0486](decisions/0486-share-control-plane-utc-timestamp-codec.md): use the canonical UTC timestamp codec in Project Checks.
- [ADR 0485](decisions/0485-isolate-project-check-receipt-sanitizer.md): isolate strict reconstruction of public receipts from untrusted artifacts.
- [ADR 0484](decisions/0484-enforce-canonical-domain-json-conversion.md): enforce the canonical domain-value to JSON conversion owner.
- [ADR 0483](decisions/0483-share-core-private-boundary-and-result-contract.md): share private-API guards and RunPod result contracts across Python packages.
- [ADR 0482](decisions/0482-use-public-dataclass-reflection-api.md): replace private dataclass metadata access with `dataclasses.fields()` and enforce private attribute boundaries.
- [ADR 0481](decisions/0481-cover-qualified-gateway-private-imports.md): cover both relative and package-qualified imports in the Gateway private API guard.
- [ADR 0480](decisions/0480-forbid-gateway-cross-module-private-apis.md): enforce Gateway module-local private helpers.
- [ADR 0479](decisions/0479-name-provider-observation-encoding-contract.md): expose bounded provider-observation bytes as an explicit evidence contract.
- [ADR 0478](decisions/0478-centralize-public-run-projection-service-api.md): route safe run projections through one explicit service boundary.
- [ADR 0477](decisions/0477-expose-prepared-run-persistence-service-api.md): make the single prepared-run persistence seam an explicit service API.
- [ADR 0476](decisions/0476-use-shared-sql-json-null-expression.md): reuse one SQL/JSON-null predicate across submission and recovery.
- [ADR 0475](decisions/0475-local-workload-revalidation-belongs-to-submission.md): keep current registered-workload verification inside the submit use case.
- [ADR 0474](decisions/0474-centralize-missing-backend-result-construction.md): centralize the pure missing-backend result builder with terminal record validation.
- [ADR 0473](decisions/0473-isolate-gateway-terminal-record-normalization.md): isolate pure Gateway terminal result validation and bounding from persistence and recovery orchestration.
- [ADR 0472](decisions/0472-isolate-modal-provider-observation.md): give fixed-provider observation, cancellation, cleanup, and public result projection one Modal adapter owner.
- [ADR 0471](decisions/0471-unify-owner-profile-integer-parsing.md): share bounded owner-training profile integer parsing while preserving input-type boundaries.
- [ADR 0437](decisions/0437-derive-provider-runtime-package-boundary.md): derive the packaging architecture check from the copied runtime directory.
- [ADR 0436](decisions/0436-bind-runpod-plan-to-one-configuration-snapshot.md): validate and build each RunPod plan from one normalized environment snapshot.
- [ADR 0435](decisions/0435-generate-the-cross-runtime-artifact-chunk-limit.md): generate the MCP artifact chunk bound for Worker and Modal readers.
- [ADR 0434](decisions/0434-share-owner-training-artifact-range-reads.md): share bounded file-range validation for owner-training checkpoints and artifacts.
- [ADR 0433](decisions/0433-isolate-worker-domain-dependency-guards.md): isolate Worker domain dependency and provider journal ownership checks.
- [ADR 0432](decisions/0432-reject-zero-length-canonical-hex.md): align Modal lowercase-hex validation at the zero-length boundary.
- [ADR 0431](decisions/0431-remove-unused-mcp-scope-alias.md): remove the
  unused MCP scope-parsing forwarding API.
- [ADR 0430](decisions/0430-split-github-installation-access-tests.md):
  separate multi-installation GitHub access tests from exact repository authorization.
- [ADR 0429](decisions/0429-isolate-worker-http-codec-architecture-check.md):
  isolate bounded HTTP body and shared JSON codec ownership checks.
- [ADR 0428](decisions/0428-isolate-worker-artifact-architecture-check.md):
  isolate R2 artifact storage and transfer ownership checks.
- [ADR 0427](decisions/0427-isolate-worker-crypto-architecture-check.md):
  isolate Worker cryptographic ownership checks from the composite architecture checker.
- [ADR 0426](decisions/0426-isolate-worker-test-infrastructure-check.md):
  isolate Worker test-fixture ownership checks from runtime architecture rules.
- [ADR 0425](decisions/0425-isolate-worker-github-architecture-check.md):
  isolate GitHub ownership rules from the composite Worker architecture check.
- [ADR 0424](decisions/0424-isolate-worker-configuration-architecture-check.md):
  isolate configuration ownership verification from the composite Worker
  architecture checker.
- [ADR 0423](decisions/0423-sites-request-media-type-owner.md): give request
  media-type matching one HTTP boundary owner.
- [ADR 0422](decisions/0422-sites-html-response-owner.md): give the Sites
  shared HTML response shell and security headers one leaf owner.
- [ADR 0421](decisions/0421-gateway-service-worker-test-owners.md): separate
  Gateway service API tests from Worker lifecycle tests.
- [ADR 0420](decisions/0420-gateway-public-run-integrity-projection.md): keep
  public run integrity checks in one Gateway projection owner.
- [ADR 0419](decisions/0419-strict-provider-adapter-capabilities.md): derive
  and validate provider capability projections from canonical registries.
- [ADR 0418](decisions/0418-version-owner-training-readiness.md): version the
  owner-training readiness contract.

- [ADR 0417](decisions/0417-generate-mcp-result-schema-for-gateway.md):
  generate the legacy Gateway output schema from the canonical MCP envelope.
- [ADR 0410](decisions/0410-validate-runpod-cleanup-receipts.md): validate
  persisted RunPod cleanup evidence before resuming account-lease release,
  while retaining legacy receipt compatibility.
- [ADR 0411](decisions/0411-share-bounded-output-truncation.md): share the
  provider runtime's bounded UTF-8 output truncation with Gateway backends.
- [ADR 0412](decisions/0412-common-candidate-success-observation.md): require
  one exact successful-observation contract for Kaggle and Hugging Face.
- [ADR 0413](decisions/0413-share-staged-payload-digest-folding.md): share
  deterministic digest folding while keeping payload file selection and
  validation separate.
- [ADR 0414](decisions/0414-require-exact-integer-provider-result-fields.md):
  reject booleans and integral floats as provider exit codes or fixed step counts.
- [ADR 0415](decisions/0415-bind-gateway-observations-to-shared-provider-contract.md):
  run the common observation cases at Gateway normalization and bind nested run IDs.
- [ADR 0416](decisions/0416-keep-provider-cleanup-evidence-specific.md): keep
  cleanup evidence provider-specific while sharing only normalized lifecycle states.
- [ADR 0409](decisions/0409-share-provider-run-identity-contract.md): share
  owner-run identity validation while preserving provider-specific handles.
- [ADR 0408](decisions/0408-centralize-runpod-rest-http-transport.md): centralize
  RunPod REST transport while preserving v1/v2 policy and response differences.
- [ADR 0407](decisions/0407-split-training-lifecycle-integration-tests.md):
  separate training projection tests from provider-observation lifecycle tests.
- [ADR 0406](decisions/0406-centralize-sites-provider-adapter-test-environment.md):
  centralize the shared provider-adapter environment used by Sites integration
  tests and reject inline credential setup.
- [ADR 0405](decisions/0405-delegated-operation-test-ownership.md): align
  delegated provider tests with existing-run operations, reconciliation, and
  the end-to-end prepare/submit journey.
- [ADR 0404](decisions/0404-separate-delegated-plan-preparation-from-submission.md):
  separate adapter-backed plan preparation and persistence from exact-plan
  authorization, budget/lease reservation, and provider submission.
- [ADR 0403](decisions/0403-separate-runpod-submission-from-lifecycle.md):
  separate exact-plan RunPod submission from existing-run lifecycle operations.
- [ADR 0402](decisions/0402-centralize-canonical-json-bytes.md): keep canonical
  JSON byte encoding in one shared Python owner.
- [ADR 0381](decisions/0381-modal-custom-training-artifact-contract-owner.md):
  share custom-training metric and artifact manifest rules between the trusted
  producer and provider-side result validator.
- [ADR 0380](decisions/0380-github-user-token-syntax-owner.md): share GitHub
  OAuth access/refresh token syntax without merging their lifecycle policies.
- [ADR 0379](decisions/0379-worker-padded-base64-decoder.md): keep standard
  padded Base64 parsing in one Worker codec, separate from Base64URL.
- [ADR 0378](decisions/0378-generated-map-training-label-contract.md): keep
  MAP dataset/run-name validation identical in Worker schema, runtime, and Modal.
- [ADR 0377](decisions/0377-one-experiment-idempotency-key-contract.md): share
  ordinary prepare idempotency syntax between runtime validators and MCP schema.
- [ADR 0376](decisions/0376-one-runpod-provider-job-id-owner.md): keep the
  provider-managed RunPod Serverless job ID grammar in one internal owner.
- [ADR 0375](decisions/0375-one-sites-oauth-pkce-challenge-owner.md): derive
  GitHub App and MCP OAuth PKCE challenges through one RFC 7636 boundary.
- [ADR 0374](decisions/0374-single-source-architecture-graph-measurements.md):
  keep one graph-count snapshot and compare every measurement with its source
  architecture guard.
- [ADR 0373](decisions/0373-one-fixed-length-base64url-validator.md): validate
  OAuth and MCP fixed-byte tokens through `base64url.js`, including canonical
  unused pad bits, while keeping prefixes and protocol semantics local.
- [ADR 0372](decisions/0372-one-sites-worker-hex-syntax-owner.md): route
  Worker lowercase-hex validation through `hex.js` and catch reordered local
  character classes in the architecture guard.
- [ADR 0371](decisions/0371-one-ed25519-signature-wire-encoding.md): keep the
  Ed25519 signature byte/text wire format in one small dependency-free codec,
  while domain boundaries retain signature policy and errors.
- [ADR 0336](decisions/0336-distinguish-github-browser-and-gpu-control-link.md):
  `connected` reports the persisted owner-bound GitHub authorization callback,
  not the user's browser sign-in or GitHub App installation state.
- [ADR 0337](decisions/0337-canonical-github-owner-setup-guide.md): keep the
  owner-facing GitHub installation and authorization procedure in one canonical
  setup guide; component READMEs link to it instead of copying mutable steps.
- [ADR 0338](decisions/0338-scope-training-native-confirmation-to-sites.md):
  scope training submit's native confirmation to ChatGPT Sites and require
  generic MCP OAuth clients to use the exact-plan Site confirmation flow.
- [ADR 0339](decisions/0339-surface-plan-authorization-by-mcp-transport.md):
  show generic MCP OAuth clients the exact-plan confirmation URL during
  prepare/status and withhold submit until that authorization is recorded.
- [ADR 0333](decisions/0333-shared-jsonrpc-identifier-contract.md): share
  accepted JSON-RPC request IDs and numeric bounds across Sites and Gateway.
- [ADR 0332](decisions/0332-reject-duplicate-sites-json-keys.md): reject
  duplicate JSON object keys consistently through the Sites JSON codec.
- [ADR 0331](decisions/0331-one-jsonrpc-identifier-validator.md): normalize
  JSON-RPC IDs through one protocol owner for dispatch and HTTP auth errors.
- [ADR 0330](decisions/0330-one-exact-schema-version-validator.md): validate
  Python schema versions through one exact-integer contract.
- [ADR 0329](decisions/0329-shared-bounded-yaml-policy-parser.md): load GPU,
  result, and paid-execution policy files through one bounded strict parser.
- [ADR 0328](decisions/0328-strict-effective-gpu-policy-consumers.md): validate
  effective GPU limits at paid-plan and RunPod pricing boundaries without
  Python numeric coercion.
- [ADR 0327](decisions/0327-strict-packaged-gpu-policy-input.md): reject
  duplicate keys, permissive Python booleans, and unbounded input when loading
  the packaged Python GPU execution policy.
- [ADR 0163](decisions/0163-preserve-uncertain-zerogpu-receipts.md): missing
  Hugging Face ZeroGPU receipts remain unresolved, and unsupported cancellation
  cannot be reported as completed.
- [ADR 0235](decisions/0235-gateway-test-suite-manifests.md): Gateway CI suite
  membership is explicit, complete, and checked against all test modules.
- [ADR 0236](decisions/0236-gateway-workload-registry-test-ownership.md):
  workload-registry and OAuth-scope ownership contracts have a focused suite.
- [ADR 0237](decisions/0237-gateway-process-environment-test-ownership.md):
  process-environment access scans and their owner tests have a focused suite.
- [ADR 0239](decisions/0239-atomic-github-installation-capacity.md): enforce
  the per-owner installation limit inside the atomic OAuth completion claim.
- [ADR 0240](decisions/0240-github-installation-completion-store-owner.md): keep
  GitHub connection persistence and atomic conflict classification in one D1
  store operation.
- [ADR 0241](decisions/0241-github-app-setup-guide-configuration-owner.md): keep
  the GitHub App setup-guide URL with shared App configuration, not connection
  orchestration.
- [ADR 0242](decisions/0242-gateway-artifact-read-test-owner.md): keep Gateway
  artifact-read authorization, chunking and expiry tests in their own contract
  module.
- [ADR 0243](decisions/0243-provider-observation-result-container.md): require
  provider observation results to be objects or null at both runtime boundaries.
- [ADR 0244](decisions/0244-provider-adapter-run-state-vocabulary.md): validate
  provider observations against their narrower lifecycle-state contract.
- [ADR 0164](decisions/0164-preserve-provider-state-error-in-submit-journal.md):
  the asynchronous submit journal preserves the typed ZeroGPU state-unavailable
  code while keeping the run uncertain.

- [Project status](../STATUS.md) is the current-state entry point. GitHub PR
  and deployment records remain authoritative for live review, CI, and hosted
  state; architecture documents link to them instead of copying volatile
  checkpoints.
- [ADR 0181](decisions/0181-live-pull-request-status-authority.md): use the
  live GitHub PR for its changing head, review decision, and checks; keep only
  dated snapshots and stable product-code identities in repository status.
- [ADR 0182](decisions/0182-archive-release-status-history.md): keep Project
  Status concise and preserve detailed snapshots in a dated archive.
- [ADR 0185](decisions/0185-single-owner-training-terminal-projection.md): use
  one terminal-state projection rule for live and persisted owner-training
  views, while keeping durable cleanup proof in D1.
- [ADR 0186](decisions/0186-bounded-text-contract-owner.md): use one lexical
  validator for bounded control-plane text while preserving domain errors.
- [ADR 0187](decisions/0187-unified-control-plane-text-owner.md): extend the
  bounded validator into a shared trimmed-text owner for authorization inputs
  without inventing new limits.
- [ADR 0188](decisions/0188-capability-text-contract-owner.md): reuse the
  same lexical owner for capability/workload text while keeping collection
  constraints local.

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
- [ADR 0109](decisions/0246-split-python-architecture-guards.md): split
  architecture tests by dependency, Gateway, provider, and core-contract
  ownership while preserving every test AST.
- [ADR 0121](decisions/0258-gateway-evidence-canonical-json-owner.md): candidate
  receipts and provider observations use the core canonical JSON encoder while
  retaining their own bounds and domain errors.
- [ADR 0122](decisions/0259-gateway-admission-selection-digest-owner.md): CPU
  admission and GPU selection share the core SHA-256 digest implementation.
- [ADR 0123](decisions/0260-dynamic-oauth-client-id-digest-owner.md): dynamic
  OAuth client IDs use the core digest while preserving their stable identifier.
- [ADR 0124](decisions/0261-paid-authorization-storage-canonical-json.md):
  paid-authorization persistence shares the core encoder with signature checks.
- [ADR 0125](decisions/0262-provider-challenge-canonical-json.md): provider
  challenge normalization and hashing share the core JSON encoder.
- [ADR 0120](decisions/0257-reconcile-provider-target-and-source-map.md): keep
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
- [ADR 0217](decisions/0217-multiple-github-installations-per-owner.md): one
  owner identity can connect multiple personal/organization installations;
  source reads remain repository-scoped.
- [ADR 0218](decisions/0218-github-repository-access-bounds.md): GitHub
  repository pagination and aggregate limits have one policy owner.
- [ADR 0219](decisions/0219-github-source-authority-is-installation-coverage.md):
  all-repository installations expose current and future private sources
  without per-repository installation selection; exact-source reads remain
  read-only and do not authorize compute.
- [ADR 0216](decisions/0216-github-all-repository-read-installation.md) and
  [ADR 0221](decisions/0221-exact-repository-authorization-without-enumeration.md):
  distinguish installation coverage from exact-repository authorization and
  keep source tokens bound to the immutable identity of one repository.
- [ADR 0222](decisions/0222-github-repository-identity-owner.md): GitHub
  owner/repository syntax and exact metadata-route parsing have one owner.
- [ADR 0008](decisions/0008-runpod-owner-selected-execution.md): the RunPod
  fixed canary is not an owner-selected execution route; retry, isolation,
  billing, and durable results must be proven before adding one.
- [ADR 0010](decisions/0010-colab-cli-owner-runner.md): superseded proposal
  for a local Colab CLI runner; retained as history and must not be revived.
- [ADR 0011](decisions/0011-hosted-colab-mcp-provider.md): superseded historical
  proposal for a hosted Colab provider; the current decision retires Colab.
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
- [ADR 0313](decisions/0313-retire-gateway-provider-import-aliases.md):
  Gateway uses the Sites-owned provider runtime through one private namespace;
  unreferenced top-level import aliases were removed. ADR 0078 is superseded.
- [ADR 0079](decisions/0079-isolate-workload-payload-imports.md): workload
  payloads cannot import trusted control-plane packages; cross the boundary
  through bounded inputs and results.
- [ADR 0080](decisions/0080-provider-runtime-lifecycle-state-owner.md): the
  packaged provider runtime consumes generated observation states from the
  shared lifecycle contract.
- [Historical Colab decision record](google-colab-provider.md): why the
  provider was retired and what history/migrations remain; not setup or
  execution guidance.
- [Google Colab retirement notice](../GOOGLE_COLAB_CLI.md): current product
  boundary and compatibility behavior. Standalone Colab clients are outside
  GPU Control's owner-bound run, budget, artifact, and cleanup lifecycle.
- [ADR 0149](decisions/0149-colab-history-artifact-read-boundary.md): keep
  historical Colab R2 reads namespace-specific and remove the unused writer.
- [ADR 0150](decisions/0150-gate-results-on-terminal-cleanup.md): withhold
  results and artifacts until the same owner-bound run is terminal and cleanup
  is confirmed.
- [ADR 0151](decisions/0151-require-terminal-state-for-retired-results.md):
  enforce the same terminal-and-cleanup requirement for retired-provider
  result compatibility reads.
- [ADR 0152](decisions/0152-defer-legacy-gateway-retirement.md): keep Sites as
  the product boundary while deferring Gateway deletion until real callers
  and external resources are reconciled.
- [ADR 0153](decisions/0153-scope-adapter-auth-errors.md): scope adapter auth
  errors to signed-request verification and report artifact failures separately.
- [ADR 0154](decisions/0154-retired-provider-policy-owner.md): give retired
  provider compatibility identifiers and rejection one policy owner.
- [ADR 0155](decisions/0155-require-terminal-cleanup-for-local-run-outputs.md):
  keep local run output hidden until terminal state and cleanup are confirmed.
- [ADR 0156](decisions/0156-gate-r2-artifact-reads-on-cleanup.md): use that
  same readiness policy before reading direct R2 artifact chunks.
- [ADR 0157](decisions/0157-use-provider-lifecycle-terminal-policy.md): keep
  provider terminal-and-cleanup decisions on the generated lifecycle policy.
- [ADR 0158](decisions/0158-classify-public-run-terminal-states.md): classify
  public run completion separately from provider terminal observations.
- [ADR 0159](decisions/0159-project-legacy-terminal-results-as-cleanup-pending.md):
  preserve legacy terminal evidence without exposing unverified outputs.
- [ADR 0160](decisions/0160-use-modal-assessment-for-training-readiness.md):
  derive owner-training budget readiness from the validated Modal assessment.
- [ADR 0161](decisions/0161-centralize-training-reconciliation-order.md):
  keep owner-training stale-response ordering in the generated lifecycle contract.
- [ADR 0162](decisions/0162-centralize-training-cancellation-eligibility.md):
  centralize owner-training cancellation eligibility and preserve polling after cancel request.
- [MCP client connection](../../sites/gpu-control-sites/MCP_CLIENTS.md):
  source-level OAuth client requirements, owner link, scopes and release gate.
- [Refactoring backlog](refactoring-backlog.md): ordered, evidence-linked
  architecture work with dependencies and acceptance conditions; this contains
  only open work.
- [Historical task briefs](archive/refactoring-task-briefs.md): completed and
  superseded task statements retained for traceability, not current status.
- [Refactoring progress](refactoring-progress.md): completed batches and
  remaining product/release acceptance, kept separate from the task pool.
- [Chat operations](chat-operations.md): registered workload lifecycle and
  provider contract.
- [Selected-repository experiments](chatgpt-selected-repository-experiments.md):
  owner-selected GitHub source and constrained custom training lane.
- [Sites provider control plane](sites-four-provider-control-plane.md):
  fixed-workload four-provider topology and the retired Colab boundary.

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
