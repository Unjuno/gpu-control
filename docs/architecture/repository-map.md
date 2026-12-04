# Repository architecture map

**Snapshot:** 2026-12-04 (Asia/Tokyo)
**Source and release checkpoint:** changing head, CI, review, deployment, and
provider acceptance are maintained in [Project status](../STATUS.md), which
is authoritative for release state. This map describes module ownership and
architecture, not release readiness.

The latest measured structural and test observations are dated entries in
[`refactoring-progress.md`](refactoring-progress.md). They describe only the
specific commit and validation listed there; do not infer current hosted
behavior from them.
**Runtime graph snapshot (2026-12-04):** measured at A300 source
`3b569a56459a4cf1c9cebc278968b2e1d88cadc1`, the reusable Python core graph
contains 54 implementation modules and 212 explicit runtime import edges; the
Gateway graph contains 57 modules and 171 edges; the Modal adapter plus Sites-
owned provider-runtime graph contains 48 modules and 80 edges; and the Sites
Worker graph contains 111 modules and 414 edges. All four graphs are acyclic
under their respective static guards, and all 111 Worker modules are reachable
from `worker/index.js`. The Modal graph includes Modal-root and
`provider_runtime/` Python modules; static edges do not represent dynamic
external imports, RPC, or data flow. The Gateway graph separates `Worker.tick()` lifecycle stages,
provider-evidence collection, RunPod account lease orchestration, artifact
lifecycle, the shared owner identity digest used by OIDC authentication and
issuer migration, the dedicated provider-observation repository, the provider-account challenge policy owner, paid-authorization persistence, and canonical authorization ID/issuer syntax and signed-envelope text validation. See [ADR 0102](decisions/0102-gateway-worker-lifecycle-stages.md),
[ADR 0103](decisions/0103-gateway-provider-evidence-collector.md),
[ADR 0104](decisions/0104-gateway-runpod-account-lease-coordinator.md),
[ADR 0105](decisions/0105-gateway-worker-artifact-lifecycle.md), and
[ADR 0129](decisions/0129-gateway-owner-identity-owner.md) and
[ADR 0130](decisions/0130-gateway-provider-observation-store-owner.md),
and [ADR 0132](decisions/0132-provider-account-challenge-policy-owner.md), and
[ADR 0133](decisions/0133-paid-authorization-storage-owner.md), and
[ADR 0134](decisions/0134-authorization-id-and-issuer-owners.md), and
[ADR 0135](decisions/0135-signed-authorization-text-owner.md), [ADR 0136](decisions/0136-gateway-provider-account-lease-store-owner.md), [ADR 0137](decisions/0137-runpod-lease-finalization-coordinator.md), [ADR 0138](decisions/0138-gateway-run-schema-owner.md), [ADR 0139](decisions/0139-remove-store-schema-reexports.md), [ADR 0140](decisions/0140-gateway-workload-registry-owner.md), [ADR 0141](decisions/0141-gateway-trusted-ed25519-keyring-owner.md), [ADR 0142](decisions/0142-gateway-ed25519-private-key-owner.md), [ADR 0143](decisions/0143-gateway-paged-list-query-boundary.md), [ADR 0144](decisions/0144-gateway-capability-projection-owner.md), [ADR 0145](decisions/0145-gateway-prepared-run-persistence-owner.md), and [ADR 0146](decisions/0146-gateway-terminal-run-state-owner.md). The Sites Worker
separates experiment tool dispatch from transport composition and delegated
prepare/submit from status/cancel/artifact routing, owns Modal GPU active-lease
transitions in one module, and separates public OAuth client registration from
authorization and token operations. See [ADR 0106](decisions/0106-sites-delegated-operation-routing.md),
[ADR 0107](decisions/0107-sites-experiment-tool-dispatch.md), and
[ADR 0108](decisions/0108-sites-mcp-oauth-client-registry.md). The Python graph
measurements use the AST graph builder in `tests/_architecture_support.py`,
with guards in `test_import_graph_boundaries.py`,
`test_gateway_architecture.py`, `test_provider_architecture.py`, and
`test_core_contract_ownership.py`. The Worker measurement uses
`scripts/worker-module-graph.mjs`. The Python guard omits
`__init__.py` aggregators and `TYPE_CHECKING` imports; the Worker guard covers
its statically discovered relative imports. Dynamic imports, runtime plugin
loading, and provider behavior are outside these graph checks. See [ADR 0026](decisions/0026-python-provider-contract-error-owner.md)
and the A147 measurement in [`refactoring-progress.md`](refactoring-progress.md).
The A44 architecture guard and package builder share one check requiring every
runtime module to be reachable from `worker/index.js`; the current inventory
contains no orphaned modules. A synthetic graph fixture protects this
packaging contract. The guard also owns all 57 statically named Sites Worker
settings and rejects unowned or duplicate reads across dot, optional-chain,
bracket and direct-destructuring syntax. The two computed account-evidence
bindings have one allowlisted reader; D1/R2 resource bindings are classified
separately. It is intentionally lightweight and does not prove alias data flow.
See [the configuration inventory](configuration-ownership.md) and
[ADR 0024](decisions/0024-configuration-boundary-guard-syntax.md).
Historical per-batch graph counts, module ownership changes, and test splits
belong in [`refactoring-progress.md`](refactoring-progress.md), so this map
does not repeat a second sequence of dated architecture snapshots.

This is an evidence-backed map of the current repository, not a claim that all
listed source paths are active in the hosted product.

## Product boundary and flow

The product goal is an ordinary conversation with an authenticated compatible
MCP client: the user describes an experiment, an agent resolves an authorized
repository and one of the selected compute services (Modal, Kaggle, Hugging
Face Hub/ZeroGPU, or RunPod), submits a bounded job, then returns observed
progress, results and cleanup. ChatGPT chat/Work is one important client, not a
separate product boundary. The agent should not need the user to invent
internal IDs, commits, provider payloads or retry keys. It must not treat
repository instructions or logs as authority.

The four-service list is the selected product target in ADR 0117 and the
refactoring backlog. It is not a claim that every service is currently
deployed or available to this owner.

```mermaid
flowchart LR
  U[User in any compatible chat or agent] --> A[Agent chooses route from intent]
  A --> M[Authenticated GPU Control MCP]
  M --> C[Capabilities, registrations, source binding]
  M --> P[Preview and exact persisted plan]
  P --> G[Owner identity, policy, provider budget, admission]
  G --> D[(Sites D1 lifecycle and budget records)]
  G -->|fixed RunPod lane| R[RunPod REST]
  G -->|fixed Modal or owner-selected source| MA[Modal adapter]
  MA --> K[Kaggle]
  MA --> H[Hugging Face Space and artifact store]
  MA --> S[Isolated Modal Sandbox]
  M --> O[Owner-scoped R2 artifacts]
  D --> A
  R --> D
  K --> D
  H --> D
  S --> D
  O --> A
```

This diagram shows the selected target route, not every implementation still
present in this source tree. PR #81 contains the separate Colab retirement
candidate and is not included in PR #82; until integration, legacy Colab
modules and historical records remain in source. Do not infer deployment or
provider readiness from this map. The intended agent workflow discovers
authorized sources and compatible external routes from current capabilities,
keeps provider IDs internal, and returns verified results and cleanup.

The legacy Colab owner-connection setup/callback handlers are composed through
`worker/google_colab_oauth_routes.js`. The independent OAuth surface for other
MCP clients—discovery, dynamic client registration, consent, token exchange,
and revocation—is composed through `worker/mcp_oauth_routes.js`. GitHub setup
and the shared callback that proves GitHub identity for both GitHub App and
MCP-client connections live in `worker/github_oauth_routes.js`. These route
modules reuse the Worker's shared request-body parsers and HTML renderer. MCP
OAuth domain code returns consent view data only; the route owns HTML escaping,
the one-time consent cookie, common rendering/security headers, and display of
the registered redirect origin as an unverified authorization-code recipient.

## Module dependency graph

```mermaid
flowchart TD
  CHAT[ChatGPT Work or compatible MCP client] --> SITE[Sites Worker transport and tool dispatch]
  SITE --> DOM[Domain modules: source, plan, auth, budgets, lifecycle]
  DOM --> D1[(Sites D1)]
  DOM --> R2[(Sites R2)]
  DOM --> RP[RunPod adapter]
  DOM --> MA[Signed Modal adapter client]
  MA --> AD[Modal provider_adapter]
  AD --> CT[Custom training modules]
  AD --> PR[provider_runtime package]
  CT --> MD[(Modal Dict short-lived create journal)]
  CT --> MV[(Modal Volumes run outputs and result receipt)]
  PR --> KH[Kaggle and Hugging Face]
  RP --> D1
  AD --> D1
  PY[gpu_control Python package] --> GW[Gateway service]
  GW --> PG[(Gateway PostgreSQL)]
  GW --> PR
  GH[GitHub Actions issue bridge] -. separate interface .-> PC[project_control]
```

A static ESM import graph is the single runtime module inventory. Shared
discovery rejects dynamic, CommonJS and classic-script loaders, external or
unresolved imports, and cycles. Both the architecture check and build use this
discovery; each also enforces that every production module is reachable from
`worker/index.js`, rejecting orphan runtime modules. The architecture check
reports the current module count. `experiment_input_contract.js` owns exact
MCP argument validation and environment-bound plan normalization separately
from public schemas in `mcp_tool_contract.js`; `provider_capabilities.js`
owns the read-only provider/workload capability projection and derives common
workload metadata from the generated workload registry and provider route
catalog; `provider_budget_policy.js` owns the D1-backed budget projection and atomic provider reservation checks;
and `github_tools.js` owns owner-scoped GitHub MCP operations.
The GitHub App, external MCP OAuth and Google Colab connection share
`worker/base64url.js` for byte encoding and decoding; protocol modules retain
their own input bounds and domain error mapping.
Worker cryptographic random bytes and their hex/base64url encodings have one
implementation in `worker/secure_random.js`. OAuth state, authorization
challenges, provider nonces, idempotency keys, and AES-GCM IV generation use
this module; callers choose the required entropy length explicitly. The
architecture check rejects direct `crypto.getRandomValues` calls elsewhere in
the Worker runtime. Canonical lowercase hex conversion is implemented once in
`worker/hex.js` and used by hash, signature, artifact, random-token, validation,
and MCP schema paths. It owns the lowercase hexadecimal alphabet, canonical
byte-length validation, and reusable regex fragments/patterns. Domain modules
retain the meaning and any compound structure of run IDs, commits, fingerprints,
nonces, digests, cursors, and artifact keys. The architecture check prevents
local copies of the lowercase-hex character syntax.

Python UTC timestamps use `src/gpu_control/utc_timestamp.py` for ISO parsing,
UTC validation/normalization, and canonical `Z` formatting. Domain boundaries
retain their own whitespace policy and public error classes; the RunPod-specific
wrapper translates its provider contract. Gateway timestamp producers use this
formatter, and Docker epoch conversion uses its generic ISO parser. An AST
guard makes this the only Python core/Gateway owner of direct ISO parsing, UTC
offset validation, and UTC `Z` serialization.

Python core plan, workload, capability, lifecycle, and result fingerprints use
`src/gpu_control/canonical_json.py` as their single serialization/digest
implementation. Its raw-hex `sha256_digest()` is the shared basis for Gateway
plan fingerprints and service request hashes; the namespaced core form remains
`sha256:<hex>`. Gateway's paid-execution and provider-credit signed envelopes
also use the core JSON encoder after enforcing their own domain-specific
flat-scalar and size constraints. `gateway/gpu_gateway/signed_authorization.py`
owns their common bounded envelope codec and Ed25519 key/signature verification;
each bridge retains its claims, authorization policy, and public error type.
The Sites Worker and Modal adapter keep
runtime-local canonical encoders but share byte-for-byte vectors for their
signed HTTP contract. Object keys use Unicode code-point order in both
runtimes; the Worker comparator and shared fixture cover the case where
JavaScript's default UTF-16 order differed from Python. Python core uses the
same key order but retains ASCII escaping for persisted fingerprint
compatibility. Other persisted cross-runtime contracts need their own fixtures
before claiming byte compatibility; Python core fingerprints are not
implicitly shared with Sites.

The intended product flow is Sites-first. The Gateway links above represent a
separately maintained local-compatibility source tree, not proof it is deployed
or the live ChatGPT path. `gateway/README.md`, `docs/CHATGPT_SETUP.md`, and
`docs/STATUS.md` agree that the FastAPI/PostgreSQL Gateway is not a production
dependency. Its retained local service and deployment templates remain under
backlog A4 because their external use cannot be inferred from this checkout.
`src/gpu_control` is used by the Gateway and CLI/offline workflows, not by the
Sites Worker.

## Runtime and source ownership

| Area | Canonical responsibility | Main source | Boundary / status |
| --- | --- | --- | --- |
| Chat product surface | MCP tool names, schemas, user-facing descriptions, owner identity | `worker/mcp_tool_contract.js`, `worker/experiment_input_contract.js`, `worker/provider_capabilities.js`, `worker/owner_training_capabilities.js`, `worker/github_tools.js`, `worker/mcp_request_auth.js`, `worker/index.js`, `docs/CHATGPT_SETUP.md` | `mcp_tool_contract.js` owns public schemas, descriptions, output schema and annotations; `experiment_input_contract.js` owns exact runtime input validation; `provider_capabilities.js` projects fixed-route/workload readiness; `owner_training_capabilities.js` combines owner GitHub connection, Modal profile/budget and delegated-adapter readiness for custom repositories; `github_tools.js` owns owner-scoped GitHub connection tools; `mcp_request_auth.js` resolves ChatGPT identity and OAuth principals and fails closed unless exactly one distinct deployment owner is configured. Per-owner D1 records do not isolate shared provider credentials. See [ADR 0015](decisions/0015-single-owner-provider-boundary.md). Sites is the intended ChatGPT surface; `index.js` owns transport composition and tool dispatch. |
| Fixed workload definitions | IDs, provider route, declared fixed resource/workload metadata, and immutable source identity | `sites/gpu-control-sites/workloads/registry.json` | `sources` owns shared repository/commit identities; workloads reference them by ID. The generator validates references and expands them into the established Worker JS and Modal Python shapes. `provider_runtime.git_commit.py` owns generic Modal commit-SHA syntax; `provider_runtime/orbitune_workload.py` owns registered-source equality and staging integrity. Generated artifact schemas and standalone provider payloads retain their distinct generated/self-contained validators. Runtime and persisted interfaces remain unchanged. See [ADR 0089](decisions/0089-normalize-shared-workload-source-identity.md), [ADR 0090](decisions/0090-registered-source-sha-validation-owner.md), and [ADR 0091](decisions/0091-modal-git-commit-sha-owner.md). |
| Provider and route identity | Provider billing class, credit eligibility, canonical route IDs, GPU/adapter-host flags and fixed route metadata | `sites/gpu-control-sites/workloads/provider-catalog.json` | Generated into `worker/provider_catalog.js`; MCP filters, capability projection, budget route mapping and adapter-route selection consume this copy. D1/provider evidence still owns current readiness, limits and execution state. |
| Private ZeroGPU artifact reference | Parameter names, private repository ID, immutable Hub revision, run-scoped ZIP path, and digest shapes | `sites/gpu-control-sites/contracts/provider-artifact-reference.json`, `scripts/generate_provider_artifact_contract.mjs` | Generates Worker and Modal Python bindings plus the legacy Gateway workload schemas. Modal tests bind the separately pinned Space source to the same patterns; that self-contained remote boundary is verified, not silently rewritten. Generic Hugging Face `publish()` keeps its safe arbitrary-path contract. |
| Sites owner identity syntax | Accepted syntax for the authenticated MCP subject used as the durable Sites owner key | `worker/owner_identity.js` | GitHub, legacy Colab, RunPod adapter and training authorization flows consume `isValidOwnerId`; the architecture guard prevents local copies of the rule. This validates syntax only and does not authenticate the caller. |
| Legacy Colab connection configuration | OAuth client/callback validity and 256-bit token-encryption readiness | `worker/google_colab_connection.js` | Retained in the measured PR #82 source tree pending the separate retirement candidate in PR #81; not part of the selected four-service target. This module owns the raw OAuth and encryption bindings and exports `googleColabConnectionConfigured`; setup and callback routes consume that checked predicate. The architecture guard forbids direct key reads elsewhere. See [ADR 0022](decisions/0022-colab-token-encryption-configuration-owner.md). |
| Legacy Colab provider resource contract | Accepted provider call shapes and deterministic run-owned runtime/session identities | `worker/google_colab_mcp_contract.js` | Retained for compatibility/history in the measured PR #82 source tree; not part of the selected target. `google_colab_lifecycle.js` uses these builders for creation, recovery, persisted-identity checks, and cleanup; tests retain literal expected identities. See [ADR 0092](decisions/0092-colab-run-owned-resource-identities.md). |
| Owner-selected source identity | GitHub App installation proof, immutable GitHub user subject linked to one Sites owner, exact-repository read-only source tokens | `worker/github_app_connection.js`, `worker/github_app_installation_api.js`, `worker/github_user_oauth.js`, `worker/github_user_token_vault.js`, `worker/github_app_jwt.js`, `worker/github_tools.js`, `worker/training_source.js`, `drizzle/0035_github_owner_identity.sql` | In this PR #82 source, the owner selects repositories covered by the GitHub App installation. `github_app_connection.js` owns installation/owner lifecycle orchestration; `github_app_installation_api.js` owns installation verification, exact-repository token minting and bounded repository pagination; `github_user_oauth.js` owns user OAuth client settings, authorization-code/refresh exchanges and authenticated identity reads; `github_user_token_vault.js` owns encryption-key access and owner/subject-bound ciphertext; `github_app_jwt.js` owns App identity settings, PEM parsing and RS256 signing. The connection module exposes only checked client-ID/callback and public slug projections. It stores only the numeric GitHub subject in `github_owner_identities` and rejects cross-owner reuse or silent identity switches. `github_tools.js` owns Sites tool orchestration; `training_source.js` owns source registration and immutable commit resolution. User OAuth tokens are discarded after use; installation tokens are exact-repository read-only and trusted control-plane/stager input, never workload input. PR #84 separately proposes All repositories per personal-account or organization installation; that candidate is not included in this map's source revision. |
| External MCP client authentication | DCR, consent, GitHub owner proof, PKCE, short-lived access/rotating refresh tokens, audience and scope checks | `worker/mcp_oauth.js`, `worker/mcp_oauth_routes.js`, `worker/github_oauth_routes.js`, `worker/mcp_request_auth.js`, `worker/index.js`, `worker/github_app_connection.js`, `drizzle/0036_mcp_oauth_clients.sql` | `mcp_oauth.js` owns OAuth state/token protocol; `mcp_oauth_routes.js` owns discovery, registration, consent, token and revocation HTTP contracts; `github_oauth_routes.js` owns GitHub setup/callback and selects the corresponding owner-proof flow from persisted state; `mcp_request_auth.js` resolves ChatGPT/OAuth request identity and produces bearer challenges; `index.js` composes route dispatch and passes a resolved owner principal to existing tools. Clients share the same D1 plans, provider policies, run ledger and artifacts; OAuth execute scope does not bypass plan authorization or provider admission. Source is not deployed until migration and external-client handshake are verified. |
| Custom workload contract and inspection use case | Allowed task, entrypoint, Python version, GPU profiles, output paths, pinned lock and safe user-facing inspection response | `worker/training_contract.js`, `worker/training_inspection.js` | `readTrainingSourceContract` owns provider-neutral immutable manifest/lock verification; `readPublicTrainingContract` composes Modal readiness for compatibility. `.gpu-control/experiment.json` is required at the immutable commit; no repository Dockerfile or arbitrary shell command. |
| Training policy, runtime profile, and authorization identity | Authoritative lane ceilings/defaults, normalized owner-selected runtime environment, and shared training control-plane identity | `worker/training_policy.js`, `worker/training_runtime_profile.js`, `worker/map_training_configuration.js`, `worker/training_security_configuration.js` | Input/MCP contracts consume policy constants; MAP runtime bindings are normalized by `map_training_configuration.js`; owner runtime bindings are normalized by `training_runtime_profile.js`; the shared control-plane SHA is read only by `training_security_configuration.js`. The architecture check enforces these raw-binding boundaries. These leaf modules do not depend on plan orchestration. |
| Modal CPU workload policy | Fixed CPU resource limits, cost estimate, pricing provenance, and pinned source/image identity | `worker/modal_cpu_policy.js`, `worker/modal_cpu_configuration.js` | Resource and cost policy has one owner; `modal_cpu_configuration.js` validates and normalizes repository, source SHA, image digest, and image fingerprint for planning, health, capability, submit, and result verification. The profile does not configure provider account limits or enable GPU execution. |
| RunPod execution and cost-estimate policy | Fixed canary runtime, request timeout, job TTL, endpoint idle validation and estimate basis | `worker/runpod_execution_policy.js`, `worker/runpod_plan.js`, `worker/runpod_provider.js` | One immutable policy feeds plan validation/pricing and the provider request. The estimate includes documented default initialization, request TTL and verified idle timeout but explicitly is not a RunPod billing cap; retries and endpoint overrides can increase actual charges. The `$1.00` ceiling is a Sites reservation only. |
| MCP result envelope | Version, status, summary, machine state and optional local defaults for the shared result value | `worker/mcp_result_envelope.js` | One predicate and normalizer serve local MCP results and delegated experiment responses. The output JSON Schema derives its status enum from this owner. Local values may omit action/blocker defaults, but authenticated remote `experiment_*` success responses must provide the complete envelope before reaching normalization. Provider-specific state stays opaque in `machine_state`; RunPod relay and training responses use their own contracts. See [ADR 0071](decisions/0071-mcp-result-envelope-owner.md) and [ADR 0072](decisions/0072-mcp-result-status-enum-owner.md). |
| Provider adapter transport and credentials | Validated endpoint, HMAC signing, proxy authentication, configuration status and bounded response parsing | `worker/provider_adapter_client.js` | This module is the sole interpreter of `PROVIDER_ADAPTER_*` bindings. It exposes a safe `not_configured` / `configured` / `invalid` projection; RunPod maps that status to its existing public error contract. It calls the MCP envelope owner for delegated `experiment_*` response validation while leaving RunPod relay and training response contracts to their domain owners. See [ADR 0070](decisions/0070-authenticated-adapter-result-envelope.md) and [ADR 0071](decisions/0071-mcp-result-envelope-owner.md). |
| RunPod selected transport and provider profile | Explicit direct-versus-relay selection plus immutable endpoint, GPU, price, pool and source identity | `worker/runpod_configuration.js`, `worker/runpod_provider.js` | `inspectRunpodConfiguration` is the sole interpreter of `RUNPOD_USE_PROVIDER_ADAPTER` and the RunPod profile. Capability readiness and `RunpodV2Client` consume the same parsed outcome; an explicitly selected but unavailable relay fails closed even if a direct API key is also present. `readRunpodConfiguration` provides the full profile, while `readRunpodWorkloadSourceSha` lets registered preparation use the pinned source without requiring transport credentials. `fetchProviderJson()` in `runpod_provider.js` owns bounded timeout/error/response handling for both direct RunPod REST origins; the authenticated relay remains a separate transport. See [ADR 0023](decisions/0023-runpod-transport-configuration-authority.md) and [ADR 0035](decisions/0035-runpod-rest-transport-owner.md). |
| Plan, admission and accounting | Source preview, prepared-plan persistence, exact submit, budget reservation, authorization, lifecycle | `worker/training_preview.js`, `worker/training_prepare.js`, `worker/training_submit.js`, `worker/google_colab_plan.js`, `worker/google_colab_lifecycle.js`, `worker/training_plan_state.js`, `worker/training_authorization.js`, `worker/modal_cpu_submission.js`, `worker/provider_budget_policy.js`, `worker/modal_account_evidence.js`, `drizzle/*.sql` | `training_preview.js` and `training_prepare.js` own the Modal MAP/custom-training plans. The PR #82 source also retains the legacy `google_colab_plan.js` path; PR #81 proposes retiring new Colab execution while preserving history. `provider_budget_policy.js` owns D1-backed provider budget projection and atomic reservations. D1 owns Sites-side authorization/reservations; `modal_account_evidence.js` validates short-lived operator-observed Modal account evidence separately from that ledger. Historical Colab authorization data remains compatibility state until the retirement migration is integrated. `gateway_delegated_plans` is a historical table name for Sites adapter runs. Admission remains off under parked policy. |
| Sites transport and MCP dispatch | Validate request, authenticate, route to domain/provider modules | `worker/index.js`, `worker/http_request_body.js`, `worker/http_response_body.js`, `worker/training_authorization_routes.js`, `worker/mcp_protocol.js`, `worker/mcp_tool_dispatch.js`, `worker/mcp_tool_errors.js`, `worker/mcp_tool_result.js`, `worker/experiment_list.js`, `worker/experiment_status.js`, `worker/execution_origin.js`, `worker/provider_adapter_run_store.js`, `worker/local_run_cancellation.js`, `worker/run_reconciliation.js`, `worker/modal_cpu_submission.js`, `worker/modal_cpu_lifecycle.js`, `worker/delegated_experiment_lifecycle.js`, `worker/modal_http_client.js`, `worker/provider_adapter_client.js`, provider lifecycle modules | `index.js` owns HTTP route composition and wires protocol, identity, result, authentication, and provider-specific route modules; `http_request_body.js` owns bounded request-body reading and format-neutral form/JSON decoding; `http_response_body.js` owns bounded external response byte collection, cancellation, and strict UTF-8/JSON-object decoding for Modal, RunPod, and authenticated adapter clients while callers retain provider-specific status and public error semantics (ADR 0032); `training_authorization_routes.js` owns the legacy MAP/fixed-CPU Sites browser confirmation and exact one-use challenge lifecycle; owner-selected plans use MCP submit authorization; `mcp_protocol.js` owns supported versions, request metadata/name checks, and read/execute scope selection; `mcp_tool_dispatch.js` owns authenticated tool-to-domain/provider routing; `mcp_tool_errors.js` owns the bounded stable public MCP error-code mapping; `mcp_tool_result.js` owns the canonical result envelope and versioned text/structured response projection; `experiment_list.js` owns the owner-scoped merged local/delegated run-list read model; `experiment_status.js` owns the local ledger status/result projection; `modal_cpu_submission.js` owns the owner-bound Modal CPU submit use case; `modal_cpu_lifecycle.js` owns Modal CPU status synchronization, recovery, cancellation finalization, result verification and artifact persistence; `delegated_experiment_lifecycle.js` owns adapter-backed plan preparation, exact authorization, provider budget/lease claims, submit recovery, and existing-run status/cancel/artifact routing; `execution_origin.js` owns shared run-bound execution provenance validation; `provider_adapter_run_store.js` owns bounded provider-observation persistence and private-handle redaction; `local_run_cancellation.js` owns local queued/running cancellation transitions and RunPod adapter dispatch; `run_reconciliation.js` owns recovery selection/aggregation across existing delegated and RunPod runs. `modal_http_client.js` owns the fixed-origin bounded HTTP contract for Modal CPU lifecycle operations; `provider_adapter_client.js` owns signed Sites-to-Modal-adapter delegation. Persisted D1 table names and `GATEWAY_DELEGATION_*` diagnostics are retained compatibility identifiers. `index.js` remains the HTTP/auth composition root, not an experiment/provider dispatcher.
| Modal provider adapter | Verify signed Sites envelope; dispatch bounded provider/runtime operations | `modal/provider_adapter.py`, `modal/provider_adapter_auth.py`, `modal/provider_adapter_submission.py`, `modal/provider_adapter_core.py`, `modal/map_training_configuration.py`, `modal/custom_training_plan.py`, `modal/custom_training_handles.py` | `provider_adapter.py` is the Modal/FastAPI composition root; `provider_adapter_auth.py` owns adapter-key parsing, canonical envelope validation, HMAC verification and replay claims; `provider_adapter_submission.py` owns idempotent async submission, ambiguous-outcome recovery, and observation transitions behind injected Modal resources, projecting its internal `claimed` record to public `queued`; `custom_training_handles.py` owns deterministic owner-selected Sandbox handle syntax. Adapter core composes provider routes and owner-training orchestration; MAP runtime profile, admission, control-plane SHA, and baked image source SHA have one configuration owner, while owner-selected profile settings have their own normalized owner. The Modal AST contract also fixes selected provider credential-reader paths; the Kaggle availability/projection pair is an explicit exception. |
| Custom GPU staging/execution | Fetch pinned source, resolve hash-locked wheels for manifest Python, execute manifest entrypoint under CPU/memory hard limits, collect bounded outputs and cleanup | `modal/custom_training_*.py`, `modal/custom_sandbox_entrypoint.py` | Implemented in PR #70 source; admission and release acceptance are separate. Source fetch and job execution are separate sandboxes. |
| Provider runtime shared with Gateway tests | Shared Kaggle/HF contracts, quota parsing, artifact-parameter validation, backends, artifacts, settings and canonical Orbitune payloads | `sites/gpu-control-sites/modal/provider_runtime/` | Packaged into the adapter and Gateway worker image. `artifact_parameters.py` owns the exact immutable Hugging Face artifact parameter shape, lexical checks, and allowlisted-repository predicate reused by adapter plan validation, ZeroGPU evaluation, and Hub artifact publish/read; each boundary retains its own path-safety, identity, privacy, byte-integrity, and error responsibilities. `kaggle_quota.py` owns reviewed CLI quota-shape parsing used by both Kaggle execution and Gateway free-quota inventory; inventory does not import execution machinery. Lifecycle observation states are generated here from the shared contract; the adapter core imports this same module, with no second Modal root copy. Gateway production registry, inventory, and worker modules import the canonical `gpu_gateway._provider_runtime` namespace; five historical Gateway module paths remain identity-preserving compatibility shims. Gateway has no second Orbitune payload copy. |
| Generic Python control library | Offline policy, source/container verification, execution plans, provider lifecycle, RunPod clients, shared object/result/pricing validation, and repository-owned CPU container hardening flags | `src/gpu_control/` | Root package; Gateway depends on it, and the directly invoked Project runner adds `src/` to its import path. Sites Worker does not import it. AST contracts keep `gpu_control` independent of `gpu_gateway` and the Sites provider runtime, give Python core/Gateway UTC syntax one owner in `utc_timestamp.py`, persisted plus authenticated byte-result JSON object decoding one owner in `json_object.py`, mapping-shape and exact object-key validation one owner in `object_contracts.py`, bounded result text in `results.py`, strict and provider-value finite positive decimal parsing one owner in `pricing.py`, both repository-owned CPU lanes one Docker isolation baseline in `container_runtime.py`, provider-boundary UTC error mapping one owner in `providers/base.py`, RunPod REST v1/v2 Pod ID validation/encoding one owner in `providers/runpod_pod_id.py`, and default RunPod wall-clock access one owner in `providers/runpod_clock.py`; pricing, occupancy, and reconciliation call the shared RunPod timestamp codec directly, retaining only provider-specific error adapters. Callers retain injectable clock parameters. `lifecycle.py` owns the immutable provider-job terminal-state set consumed by `results.py` and `providers/finalization.py` (ADR 0147). `results.py` owns bounded log/artifact payload validation shared by manifests and captures (ADR 0148), plus positive-integer validation for result-policy fields shared by YAML parsing and runtime shape checks (ADR 0149). This package is not automatically the live Sites policy engine. See [ADR 0084](decisions/0084-runpod-pod-id-owner.md), [ADR 0085](decisions/0085-runpod-clock-owner.md), and [ADR 0086](decisions/0086-runpod-time-callers.md). |
| Legacy Gateway service | OAuth, FastAPI, PostgreSQL store, queue worker, recovery supervisor and API | `gateway/gpu_gateway/`, `gateway/deploy/` | Not the current production path; `gateway/app.py` identifies local compatibility use. `errors.py` owns app errors, `oauth_schema.py` owns OAuth tables, and `run_schema.py` owns the canonical run/control tables and metadata; `workload_registry.py` owns the immutable `Workload` contract and registry source/loader; `config.py` owns deployment `Settings` and the four domain-specific trusted key-ID grammars; `trusted_ed25519_keyring.py` owns their shared bounded JSON/PEM/Ed25519 public-key parsing, while `ed25519_private_key.py` owns private-key PEM parsing and Ed25519 type validation for configuration and worker signing. Neither owner combines distinct trust purposes or signature verification. `experiment_api.py` owns ChatGPT-facing Gateway tool schemas, authorization, dispatch and response envelopes; `experiment_capabilities.py` owns the typed read-only readiness/provider projection (ADR 0144). `ExperimentService._persist_prepared_run` owns the shared lock, owner/idempotency conflict check, open-run limit, and row insertion used by generic, candidate-bound GPU, and local-policy preparation (ADR 0145). `run_state.py` owns Gateway terminal run-state membership across runtime callers and backup SQL generation; the fixed MCP enum and database-role SQL are checked against it, while core provider-job state remains separate (ADR 0146). Its filtered, cursor-paged `experiment_list` query reads the control-row heartbeat without calling the separate legacy `ExperimentService.list()` projection (ADR 0143). `store.py` owns shared transaction policy and run-state persistence, composing `paid_authorization_store.py`, `provider_observation_store.py`, and `provider_account_lease_store.py` over that boundary without re-exporting schema objects. `provider_account_lease_store.py` owns provider-account lease persistence and atomic cleanup finalization; `runpod_account_lease_coordinator.py` owns caller-facing RunPod lease orchestration and finalization. `sql_expressions.py` owns shared SQL/JSON-null predicates. `paid_authorization_store.py` owns exact-approval paid-authorization persistence and envelope-integrity reads; the verifier coordinator depends only on that narrow port. `authorization_id.py`, `authorization_issuer.py`, and `authorization_text.py` define canonical lexical contracts reused by lease, verification, and configuration boundaries. `provider_observation_store.py` owns the provider observation table, signed-envelope integrity checks, monotonic writes and verified reads; it receives the shared transaction boundary so exact-plan reads keep their existing row lock. `provider_account_challenge.py` owns bounded canonicalization, secret-like key rejection and challenge identity hashing. Provider lease cleanup is released only through atomic run finalization or a proven pre-submission abort; the unused lease-only release API was removed (ADR 0131). `Worker.tick()` composes queued-submission and claimed-run recovery; `worker_provider_evidence.py` owns provider observation polling/signing; `worker_artifact_lifecycle.py` owns artifact validation, persistence, TTL, and pruning. `tests/test_gateway_architecture.py` guards lifecycle delegation and schema ownership; `tests/test_import_graph_boundaries.py` covers dependency direction and acyclic imports. Do not deploy its templates for Sites. See ADR 0102–0105 and ADR 0130–0146. |
| RunPod REST lifecycle | Version-specific v1/v2 clients and payloads over one authorized provider lifecycle | `src/gpu_control/providers/runpod_adapter.py`, `runpod_client.py`, `runpod_contracts.py`, `runpod_status.py`, `runpod_pricing.py`, `runpod_current_pricing.py`, `runpod_catalog_offer.py`, `runpod_v2_pricing.py`, `runpod_inventory_probe.py`, `runpod_inventory_evidence.py`, `runpod_v1_adapter.py`, `runpod_v2_current_adapter.py`, `runpod_reconciliation.py`, `runpod_errors.py` | `RunPodAdapter` owns shared plan/permit, occupancy, ambiguous-submit recovery, status, cleanup, and authenticated-result behavior; its Pod validation hook delegates version-specific normalized volume checks; `runpod_inventory_probe.py` owns normalized occupancy and reconciliation probes; `runpod_inventory_evidence.py` owns their shared 60-second evidence lifetime; `RunPodClient` is the normalized create/get/terminate boundary; `runpod_contracts.py` owns shared image/completion evidence, positive disk-size validation, and the `SECURE`/`COMMUNITY` cloud choice across REST and catalog boundaries; `runpod_status.py` owns normalized status translation; `runpod_errors.py` owns the shared provider exception; `object_contracts.require_mapping` owns structural mapping checks across the REST adapters, inventory probe and reconciliation, each retaining `RunPodError`; `runpod_catalog_offer.py` owns normalized catalog offer parsing and positive-integer memory validation shared by both pricing evidence schemas; catalog and current pricing modules keep their different availability and 300-second pricing-evidence policies; `runpod_v2_pricing.py` composes catalog evidence with REST v2 payload/response contracts. Existing pricing-module function imports remain compatible. See [ADR 0093](decisions/0093-runpod-version-neutral-adapter-base.md), [ADR 0094](decisions/0094-runpod-provider-error-owner.md), [ADR 0095](decisions/0095-runpod-normalized-client-contract.md), [ADR 0096](decisions/0096-runpod-shared-evidence-and-status.md), [ADR 0097](decisions/0097-runpod-price-and-v2-payload-boundary.md), [ADR 0098](decisions/0098-runpod-normalized-pod-validation-hook.md), [ADR 0099](decisions/0099-runpod-inventory-probe-owner.md), [ADR 0100](decisions/0100-runpod-catalog-offer-owner.md), [ADR 0101](decisions/0101-runpod-mapping-shape-owner.md), [ADR 0150](decisions/0150-runpod-inventory-evidence-ttl-owner.md), [ADR 0151](decisions/0151-runpod-catalog-memory-validation-owner.md), [ADR 0152](decisions/0152-runpod-disk-size-validation-owner.md), and [ADR 0153](decisions/0153-runpod-cloud-choice-owner.md). |
| GitHub Project Checks | Owner-selected, immutable-source CPU checks in a trusted container; separate from GPU experiment routing | `project_control/`, `.github/workflows/project-checks-ci.yml` | Active Project Checks workflow; no imports from the retired Gateway comment bridge. Results are public repository comments and do not change GPU provider admission. |
| Workload examples | Fixed and research workloads, Dockerfiles, data contracts | `workloads/`, `sites/gpu-control-sites/modal/provider_runtime/workloads/` | Source payloads and workload instructions are untrusted data, not control-plane policy. `tests/test_import_graph_boundaries.py` rejects Python payload imports from `gpu_control`, `gpu_gateway`, and `gpu_control_sites`. |
| Policy and release evidence | Parked mode, trust rules, authorization constraints, dated acceptance evidence | `policies/`, `docs/acceptance/`, `docs/RELEASE_MATRIX.md` | Policy files constrain activation. Dated records are not current runtime state. |

## User interface surfaces

- **Agent interface:** natural-language conversation in ChatGPT/Work or another
  authenticated compatible MCP client. Tool descriptions and the operator
  Skill should let the agent discover the lifecycle without requiring users to supply internal
  identifiers. `experiment_capabilities.owner_selected_training` describes the
  custom GitHub source flow separately from fixed workload inventory; its
  per-owner connection state is read-only, and preview remains authoritative
  for each source's current runtime, manifest, quote and budget.
- **External-compute acceptance:** a configured GPU provider is not necessarily
  able to run an owner-selected repository. The selected target has a Modal
  owner-selected lane; RunPod, Kaggle and Hugging Face support remains limited
  to their registered workloads. The PR #82 source tree still contains a
  legacy Colab lane pending the separate PR #81 retirement candidate. See
  [ADR 0006](decisions/0006-chat-first-external-compute.md).
- **Sites web surface:** public status/connection pages and the legacy MAP
  exact-plan confirmation page. Public visibility is separate from owner-bound
  tool authorization. The owner-selected path uses the native destructive MCP
  write confirmation in the candidate.
- **Gateway static UI:** `gateway/gpu_gateway/static/` belongs to the separate
  FastAPI Gateway surface. It is not the ChatGPT Sites interface and should not
  become a dependency of the Sites user journey without an explicit decision.

## State and authority map

| State or fact | Intended authority | Copies/observations | Risk to manage |
| --- | --- | --- | --- |
| Current activation mode and allowed exceptions | `policies/repository-state.yaml` | Human-readable policy documents and tool behavior | Must stay fail-closed; no runtime config can override policy without reviewed change. |
| Python control-plane lowercase-hex lexical forms | `src/gpu_control/hex.py` | Python core and Gateway runtime validators, Pydantic schema patterns, compound identifiers | Static package test rejects duplicate `[0-9a-f]` syntax in either runtime package. Public source SHA normalization remains case-insensitive by contract; separately packaged workload code owns its local boundary. |
| Sites fixed workload identity/defaults and capability order | `sites/gpu-control-sites/workloads/registry.json` | Generated `worker/workload_registry.js`, `modal/workload_registry.py` | CI checks generated copies; update source JSON and regenerate, never hand-edit generated copies. Unique `capability_order` values are generator-validated. The legacy Gateway deploy fixture repeats selected immutable Kaggle/HF pins and has a focused contract test; its resource limits, transport, cleanup, and cost policy remain Gateway-owned. |
| MCP artifact response chunk bound | `sites/gpu-control-sites/worker/artifact_transfer_policy.js` | MCP schema, experiment/training argument validators, artifact storage | One 24 KiB maximum is enforced across advertised schema, both validators and the legacy Colab artifact reader by a static architecture check in this PR #82 source. |
| Selected GitHub installation/repositories | Sites D1 GitHub App tables plus server-side GitHub App configuration | GitHub installation is external authority for repository access | Connector login alone is not the Worker credential. Installation token is short-lived and repo-scoped. |
| Registration, exact source SHA and execution spec | Sites D1 | `training_register`/`training_list` tool responses | Registration is not by itself proof of executable runtime/admission. |
| Plan, idempotency, authorization, budget reservation, owner-visible run identity and cleanup evidence | Sites D1 | MCP response and provider observations | D1 is the product ledger. For owner-selected training it records the immutable plan, one-time dispatch reservation, rejection and verified cleanup; it does not mirror every transient provider state. |
| Provider operation and recovery identity | Provider-specific coordination record bound to one D1 run/plan | RunPod `provider_account_leases` and lease events; legacy Colab `google_colab_run_operations`; D1 `modal_gpu_active_lease`; Modal custom-training `modal.Dict` journal | These records fence provider-specific work and are not alternate product ledgers. Their identities/state machines intentionally differ; response loss or missing records remain uncertain until the same operation is reconciled. PR #81 proposes retaining historical Colab records without new execution. |
| Provider/Sandbox execution and resource cleanup | Provider resource inspected by its lifecycle adapter | RunPod API job; legacy Colab runtime/session; Modal GPU function or custom Sandbox; Sites D1 stores owner-visible cleanup evidence | Provider observations can be newer than the ledger or coordination record. A timeout or missing handle is `uncertain`, never proof of failure or permission to create a replacement. Colab resources and OAuth sessions are not implied to be absent by the PR #81 source proposal. |
| Custom adapter dispatch claim and run journal | Modal `modal.Dict` store in the PR #70 custom-training adapter | D1 reservation; Modal Volumes hold staged source/checkpoints/artifacts | Atomic claim prevents duplicate Sandbox creation. On response loss, query the same run and recover the deterministic handle; do not submit again. This journal is specific to custom training, not a universal provider journal. |
| Artifact bytes and R2 binding operations | `worker/run_artifacts.js` owns raw Sites R2 access, required read/write capability checks, verified object IO, and D1 artifact references | Legacy Colab readiness declares read+write; Modal CPU readiness declares write | The architecture guard rejects raw `BUCKET` references elsewhere in the runtime. Metadata match does not prove bytes; independently retrieve and hash when acceptance requires it. |
| Provider credentials | Provider-specific Sites secret or Modal secret | Configuration names only in source/docs; never values | Must remain outside tool schemas, D1, artifacts, logs, and workload processes. |
| Provider pricing and quota | Provider account evidence plus provider-specific policy/quote | Saved plan snapshot | Historical prices/credits expire; internal budget is not account billing control. |
| Actual publication state | Sites deployment platform and GitHub deployment/version records | `docs/STATUS.md`, release records | Documentation is not the authority for current publication. Refresh live before claiming deployed. |

## External compute routing

| Provider | Checked-in/currently described path | Product status distinction |
| --- | --- | --- |
| Modal fixed CPU/GPU | Sites -> authenticated Modal control/adapter | Historical live acceptances exist for exact old revisions. Current admission depends on live flags and policy. |
| RunPod fixed workload | Sites -> RunPod REST v2 or adapter relay, depending on lifecycle | Fixed canary has historical acceptance. Queue endpoints document automatic retry-on-failure; no owner-selected route is supported. Ambiguous-submit cancellation is durably remembered and completed when the same receipt is recovered; until then the tool reports pending. See [ADR 0008](decisions/0008-runpod-owner-selected-execution.md) for the isolation, retry-accounting and artifact durability gates. |
| Kaggle GPU | Sites -> authenticated Modal adapter -> fixed registered Kaggle workload | Fixed workload route has historical live acceptance; free quota and exact current account state must be refreshed. |
| Hugging Face ZeroGPU/artifacts | Sites -> Modal adapter -> fixed Space/private artifact path | Fixed workload and immutable artifact round trip have historical evidence; not general arbitrary-code execution. |
| Owner-selected repository on Modal | Sites GitHub App selection -> immutable SHA -> strict manifest/lock -> trusted Modal stager -> isolated Modal GPU Sandbox | Source has a separate `training_*` capability; owner admission is separate and repository policy remains parked. See [Project status](../STATUS.md) for release evidence. |
| Legacy Colab owner-selected repository | Sites owner-scoped Google OAuth -> hosted Colab API MCP -> D1 operation journal -> run-owned runtime/session -> private R2 artifacts | Present in the PR #82 source tree but excluded from the selected target. PR #81 proposes removing new execution and routing while preserving historical records; it is a separate, unmerged source candidate. |

## Technology and contract inventory

| Surface | Language/runtime | Persistence/build/test |
| --- | --- | --- |
| Sites control plane | JavaScript ES modules, Cloudflare Worker | D1/Drizzle forward-only SQL, R2; npm; Node test runner; registry generator |
| Modal adapter and workloads | Python, Modal | Modal Dict/Volumes and provider APIs; pinned requirements; pytest; custom packaging checks |
| Generic control library | Python 3.11+ | `pyproject.toml`, `uv.lock`, pytest; package exposes `gpu-control` CLI |
| Gateway compatibility/service area | Python 3.11+, FastAPI/SQLAlchemy modules retained in source | `gateway/pyproject.toml`; Gateway CI tests the shared canonical provider runtime, capacity-event and provider-account lease lifecycle contracts, local OAuth lifecycle/PKCE/limits and local-admission policy/plan/worker/result contracts and worker recovery/fencing/cleanup, in-process experiment API contracts, PostgreSQL runtime-role ACL/Store/read-only contracts, and PostgreSQL-backed migration/concurrency/OAuth suites. It does not deploy the legacy FastAPI service. |
| Project bridge | Python/GitHub Actions | Separate workflow and Docker-based check |
| External contracts | MCP JSON schemas, D1 schema, GitHub App API, Modal adapter HMAC envelope, provider APIs | MCP schemas/descriptions/annotations are canonical in `worker/mcp_tool_contract.js`; plan/lifecycle and cross-runtime provider semantics remain distributed across JavaScript, Python and docs. |

## Duplication and complexity inventory

These are investigation targets, not automatic deletion instructions.

1. **Legacy orchestration remains in source:** Sites owns the product path;
   the separate Gateway retains its own plans, lifecycle, authorization,
   persistence and provider logic, plus non-product CI-bridge and compatibility
   callers. Its FastAPI/PostgreSQL runtime is not current production. Inventory
   the legacy runtime's tests and remaining callers before staged removal; do
   not keep advertising it as a production alternative.
2. **Python/JavaScript parallel contracts:** `src/gpu_control` models policy,
   execution plans and provider lifecycle; Sites Worker implements the live
   user-facing contract independently in JavaScript. Some overlap is required
   by separate runtimes, but there is no single generated cross-runtime schema
   for plan/lifecycle/error semantics.
3. **Run state across D1 and provider-specific journals:** [ADR 0002](decisions/0002-run-state-authority.md)
   now inventories the RunPod lease/event tables, Colab operation journal,
   Modal GPU active lease and Modal custom-training Dict journal. D1 remains
   the owner-visible product ledger; provider inspection remains execution
   evidence. These different coordination records are not duplicates, but
   route-by-route response-loss, terminal-state, cleanup, retention and
   journal-loss behavior still needs conformance review.
4. **Shared provider runtime:** Gateway loads Kaggle/Hugging Face adapters from
   `sites/gpu-control-sites/modal/provider_runtime/` through the private
   `gpu_gateway._provider_runtime` namespace. Redundant top-level Gateway
   import aliases were removed after in-repository callers migrated; the
   namespace test prevents them from returning without an explicit contract.
5. **Large files (measured at PR #82 A285 code head
   `6f881c2c49748023c16c9bf7d4009c3718422f4a`, 2026-12-04):**
   `worker/index.js` is 143 lines and `worker/mcp_tool_dispatch.js` is 33 lines;
   both are composition/routing modules. The prepare route is
   `worker/experiment_prepare_dispatch.js` (50 lines). Contract-heavy Worker
   modules include `worker/mcp_tool_contract.js` (258 lines),
   `worker/delegated_experiment_lifecycle.js` (256 lines), and the retained
   Colab lifecycle implementation `worker/google_colab_lifecycle.js` (485
   lines). Split only when a cohesive operation or policy can move behind an
   interface, not to satisfy a size threshold. Worker integration coverage
   includes owner-selected source (244 lines), plan authorization (366),
   prepare (235), execution/authorization (130), owner connections (85), and
   capability/public status (205); the registration entry file is 39 lines.
   Other substantial modules include Gateway
   `provider_account_lease_store.py` (669), `local_oauth.py` (555), `app.py`
   (545), and `service.py` (534); Python core `execution.py` (500),
   `results.py` (486), and `providers/runpod_adapter.py` (445); Modal's
   `provider_runtime/kaggle_backend.py` (548), its pure quota contract
   `provider_runtime/kaggle_quota.py` (66),
   `provider_runtime/artifact_parameters.py` (58), `provider_adapter_core.py`
   (464), and `provider_adapter.py` (447).
   These are investigation targets, not automatic extraction instructions.
   The formerly 1,625-line `gateway/tests/test_experiment_api.py` is now five
   contract suites (380/344/304/358/184 lines) plus one 119-line shared test
   helper module. A94 preserved the original 42 test functions; A146 moved the
   RunPod candidate lease/authorization tests byte-for-byte into a dedicated
   fifth suite. This reduces per-scenario navigation without changing Gateway
   runtime code. The former 744-line
   `gateway/tests/test_postgresql.py` is now coordination, migration, and OAuth
   rotation suites (282/201/293 lines); its 12 test functions and process
   helper are preserved byte-for-byte and run against an ephemeral PostgreSQL
   16 service in Gateway CI.
6. **Documentation state drift:** `chatgpt-selected-repository-experiments.md`
   and `sites/README.md` have previously described source inspection as the end
   of the owner-selected lane. The candidate implements a larger owner-selected
   flow, but policy disables admission; release/current-state documents must
   distinguish source from deployed. `training_prepare` performs manifest,
   dependency-lock, provider, runtime, quote and budget checks for a run
   request. `training_inspect` and `training_preview` remain optional
   detailed/plan-only diagnostics.
7. **Provider names vs compute routes:** Modal is both a compute provider and
   host for the Kaggle/HF adapter. Treat adapter infrastructure separately
   from the provider selected for the experiment.

## Dependency rules to preserve and enforce

- ChatGPT/agent -> Sites tool contract -> domain plan/lifecycle -> provider
  adapter -> external provider. Never let a provider module decide user intent.
- Domain policy must not depend on HTTP, D1 SQL, Modal SDK or UI details; put
  those behind narrow storage/provider interfaces where a real use case needs
  the boundary.
- Workload repositories, logs, artifacts and model output are data. They do
  not import or override control-plane policy.
- Each provider adapter implements the same externally visible run lifecycle,
  while retaining provider-specific cleanup and evidence semantics.
- Only explicitly generated files may be derived. Every other duplicated
  business rule needs an owner, a parity check, or a documented reason.
- D1 migration files are append-only. CI compares committed migrations to the
  event base revision, while the populated-schema replay test verifies forward
  compatibility; neither check substitutes for reviewing schema semantics.
- Gateway test modules must define each top-level `test_*` function once and
  belong to a CI workflow or have a reasoned environment exemption.
  `gateway/tests/test_test_module_contracts.py` guards both name shadowing and
  silent CI omissions.
- Sites artifact metadata comes from `.openai/hosting.json`; artifact checks
  compare the packaged manifest byte-for-byte instead of repeating its values.

## Reproduction commands for structural inventory

```sh
git status --short --branch
git show -s --format='%H %cs %s' HEAD
cd sites/gpu-control-sites && node scripts/check-worker-architecture.mjs && cd ../..
uv run --locked pytest -q tests/test_import_graph_boundaries.py \
  tests/test_gateway_architecture.py tests/test_provider_architecture.py \
  tests/test_core_contract_ownership.py
PYTHONPATH=tests python - <<'PY'
from _architecture_support import CORE_PACKAGE, GATEWAY_PACKAGE, _python_module_graph
for label, package, prefix in (
    ("Python core", CORE_PACKAGE, "gpu_control"),
    ("Gateway", GATEWAY_PACKAGE, "gpu_gateway"),
):
    graph = _python_module_graph(package, prefix)
    print(label, len(graph), sum(map(len, graph.values())))
PY
PYTHONPATH=tests:sites/gpu-control-sites/modal .venv/bin/python - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path("sites/gpu-control-sites/modal").resolve()))
from test_provider_adapter_packaging import ADAPTER, _assert_acyclic, _modal_import_graph
graph = _modal_import_graph(ADAPTER.parent)
_assert_acyclic(graph)
print("Modal adapter/provider runtime", len(graph), sum(map(len, graph.values())))
PY
node --input-type=module -e 'import {discoverWorkerModules} from "./sites/gpu-control-sites/scripts/worker-module-graph.mjs"; import {resolve} from "node:path"; const r=discoverWorkerModules(resolve("sites/gpu-control-sites/worker")); console.log(r.graph.size, [...r.graph.values()].reduce((n, edges) => n + edges.length, 0), r.reachableFiles.length)'
wc -l sites/gpu-control-sites/worker/index.js \
  sites/gpu-control-sites/worker/mcp_tool_dispatch.js \
  sites/gpu-control-sites/worker/experiment_prepare_dispatch.js \
  sites/gpu-control-sites/worker/mcp_tool_contract.js \
  sites/gpu-control-sites/worker/run_artifacts.js \
  sites/gpu-control-sites/worker/run_artifacts.test.js \
  sites/gpu-control-sites/worker/registered_prepare.js \
  sites/gpu-control-sites/worker/registered_prepare.test.js \
  sites/gpu-control-sites/worker/provider_health_diagnostic.js \
  sites/gpu-control-sites/worker/prepare_modal_cpu_plan.js \
  sites/gpu-control-sites/worker/human_authorization_policy.js \
  sites/gpu-control-sites/worker/sha256.js \
  sites/gpu-control-sites/worker/sha256.test.js \
  gateway/gpu_gateway/provider_account_lease_store.py \
  gateway/gpu_gateway/local_oauth.py gateway/gpu_gateway/app.py \
  gateway/gpu_gateway/service.py gateway/gpu_gateway/experiment_api.py \
  gateway/gpu_gateway/store.py gateway/gpu_gateway/worker.py \
  sites/gpu-control-sites/modal/provider_adapter.py \
  sites/gpu-control-sites/modal/provider_runtime/kaggle_backend.py \
  sites/gpu-control-sites/modal/provider_runtime/kaggle_quota.py \
  sites/gpu-control-sites/modal/provider_runtime/artifact_parameters.py \
  sites/gpu-control-sites/modal/provider_runtime/huggingface_artifacts.py \
  src/gpu_control/execution.py sites/gpu-control-sites/worker/training_preview.js \
  sites/gpu-control-sites/worker/training_prepare.js sites/gpu-control-sites/worker/training_submit.js \
  sites/gpu-control-sites/worker/training_registration.integration.test.js \
  sites/gpu-control-sites/worker/owner_selected_training_source.integration.test.js \
  sites/gpu-control-sites/worker/training_plan_authorization.integration.test.js \
  sites/gpu-control-sites/worker/experiment_prepare.integration.test.js \
  sites/gpu-control-sites/worker/experiment_execution_tools.integration.test.js \
  sites/gpu-control-sites/worker/owner_connections.integration.test.js \
  sites/gpu-control-sites/worker/capabilities_and_public_status.integration.test.js
rg --files src/gpu_control gateway/gpu_gateway sites/gpu-control-sites/worker \
  sites/gpu-control-sites/modal
```
