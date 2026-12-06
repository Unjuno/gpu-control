# Repository architecture map

**Snapshot:** 2026-12-06 (Asia/Tokyo)
**Source and release checkpoint:** changing head, CI, review, deployment, and
provider acceptance are maintained in [Project status](../STATUS.md), which
is authoritative for release state. This map describes module ownership and
architecture, not release readiness.

**Colab retirement candidate:** the active product route set is Modal, Kaggle,
Hugging Face Hub/ZeroGPU, and RunPod. The Colab implementation notes and ADRs
below are historical design records; the current candidate removes Colab from
provider selection and keeps only retired-call/history compatibility. Its D1
migrations and stored records are preserved. See [the current status](../STATUS.md).

The latest measured structural and test observations are dated entries in
[`refactoring-progress.md`](refactoring-progress.md). They describe only the
specific commit and validation listed there; do not infer current hosted
behavior from them.
The stable product-code source `888c1ab4` and changing release state are
identified in Project Status. The runtime graph snapshot below measures the
current architecture batch; dated progress entries record its exact source
commit and validation. A707 gives Modal fixed-provider observation,
cancellation, cleanup verification, and public projection one operation
owner. A708 gives Gateway terminal result validation and bounding one pure
owner; A709 adds construction of absent-backend failure records to that same
owner. A710 keeps local workload admission revalidation in the submission
use-case module. A711 removes a duplicate SQL/JSON-null expression and keeps
the shared SQL expression owner. A712 gives shared prepare persistence an
explicit `ExperimentService` API instead of an underscore-prefixed
cross-module helper. A713 routes public run projection through one explicit
service API so list and submission do not independently inject its security
settings and clock. A714 exposes bounded provider-observation encoding as a
named evidence contract used by its storage owner. The module-size inventories
keep their own dated source checkpoints.
A715 and A716 make the Gateway private-API boundary machine-checked for both
relative and package-qualified imports; A717 extends it to private attribute
reads and replaces the sole detected cross-module private metadata read with
the standard dataclass reflection API. A718 shares that guard with Python core,
moves RunPod result validation and immutable projection to the contract used by
both log and Network Volume result paths, and makes `canonical_json.py` the
single owner of domain-to-JSON value conversion. The new result-contract module
adds three core modules and three static import edges; its public API is used by
both RunPod collectors. A719 adds a source guard requiring workloads and
capabilities to use the canonical domain-value converter and forbidding the
retired `_json_value` name; this test-only batch leaves the runtime graph
unchanged.
At A707, the affected Modal modules are `provider_adapter_core.py` (222
lines) and `provider_adapter_observation.py` (126 lines). At A710, Gateway
`worker.py` is 216 lines, `worker_submission.py` is 296 lines,
`worker_terminal_record.py` is 111 lines, and `store.py` is 186 lines. At A712,
Gateway `service.py` is 346 lines and `experiment_plan_admission.py` is 119
lines. At A713, `experiment_list.py` is 92 lines and
`experiment_submission.py` is 102 lines. At A714, `provider_evidence.py` is
206 lines and `provider_observation_store.py` is 117 lines.
**Runtime graph snapshot:** measured against A732 source commit
`656cbcb0f2dbe4d102ae626c321cd2541b70707b` on 2026-12-06.
These are the canonical structural measurements;
`tests/test_architecture_map_graph_counts.py` guards Python core, Gateway,
Modal, and Project Checks counts, while the Sites Worker architecture check
guards its graph row. The Project Checks count includes runtime modules only;
its test directory is deliberately excluded.

Within the shared Kaggle runtime, `kaggle_kernel_staging.py` owns registered
manifest validation and construction of the verified private Kernel upload
tree; `kaggle_source_reconciliation.py` owns source and security-sensitive
metadata proof for an ambiguously submitted Kernel version. The backend
retains provider lifecycle orchestration. See [ADR 0441](decisions/0441-isolate-kaggle-source-reconciliation.md)
and [ADR 0442](decisions/0442-isolate-kaggle-kernel-staging.md).

| Graph | Modules | Static import edges |
| --- | ---: | ---: |
| Python core | 60 | 245 |
| Gateway | 90 | 290 |
| Sites Worker | 126 | 504 |
| Modal provider runtime | 64 | 140 |
| Project Checks runtime | 11 | 24 |

All five graphs are acyclic under their repository-owned guards. These counts
describe source imports only; dynamic provider loading and hosted state remain
separate.
Historical graph deltas belong in
[`refactoring-progress.md`](refactoring-progress.md); this map records one
current measured snapshot.

The Gateway separates strict experiment input contracts and response
construction from its owner-scoped experiment API read model (ADR 0110).
`experiment_prepare.py` owns registered-workload source/runtime/cost checks,
provider evidence selection, CPU admission, worker and artifact readiness, and
plan persistence; `experiment_list.py` owns owner-scoped filters, ordering and
opaque cursors; `experiment_api.invoke` remains the public tool dispatcher.
The Gateway also separates its
dedicated MCP HTTP transport (ADR 0118), readiness policy (ADR 0117),
provider-observation persistence (ADR 0111), paid-authorization envelope
persistence (ADR 0114), provider-account lease persistence (ADR 0115), whose
worker-facing lifecycle is composed only through
`RunPodAccountLeaseCoordinator` (ADR 0215), and workload manifest/registry
loading in `workload_config.py` (ADR 0116). Current named hotspot counts are
below.
Request-body parsing has one
`RequestBodyReader` owner (ADR 0119), and browser authentication and local
OAuth HTTP routing have one owner (ADR 0120). Local owner login/session, local
OAuth grants, and external OIDC/JWKS/browser PKCE trust are separate service
owners, sharing one opaque-token digest contract; browser cookie names have
one authority (ADR 0267, ADR 0269). `owner_identity.py` owns the issuer/subject
digest used by local and external OIDC authentication and owner migration
(ADR 0387). `oauth_pkce.py` owns S256 challenge derivation shared by local and
external OIDC; each flow retains its verifier, state, and error policy
(ADR 0388). Provider behavior suites exercise the
canonical Sites runtime, with legacy module paths isolated to compatibility
coverage (ADR 0270). `key_config.py` owns bounded Ed25519 public-key map
parsing for the provider-evidence and candidate-receipt runtime trust maps,
using `gpu_control.json_object` for strict duplicate-free JSON syntax
(ADR 0271, ADR 0334); the unused parallel key-ring parser was removed (ADR
0278). It also owns purpose-labelled private-key parsing (ADR 0272) and
bounded Base64 decoding for Gateway HMAC settings (ADR 0273). PAID/CREDIT verifier
utilities now receive trust maps through injection; their dormant runtime
environment settings fail startup (ADR 0140). Worker cryptographic settings
are isolated to the normal Worker service (ADR 0137, ADR 0139), and process
environment reads are restricted to four explicit Gateway owners (ADR 0138).
The Gateway also contains
`Worker.tick()` lifecycle stages, provider-evidence collection, RunPod account
lease orchestration, and artifact lifecycle. The signed Sites HTTP adapter has
its own router (ADR 0121), separate from delegation signature and authorization
policy. The local browser tool and approval endpoints have one HTTP adapter
(ADR 0122), while the protocol registry and MCP transport remain separate. See
[ADR 0102](decisions/0102-gateway-worker-lifecycle-stages.md),
[ADR 0103](decisions/0103-gateway-provider-evidence-collector.md),
[ADR 0104](decisions/0104-gateway-runpod-account-lease-coordinator.md),
[ADR 0105](decisions/0105-gateway-worker-artifact-lifecycle.md),
[ADR 0114](decisions/0114-gateway-paid-authorization-storage-owner.md),
[ADR 0115](decisions/0115-gateway-provider-account-lease-storage-owner.md),
[ADR 0116](decisions/0116-gateway-workload-configuration-owner.md),
[ADR 0117](decisions/0117-gateway-readiness-policy-owner.md),
[ADR 0118](decisions/0118-gateway-mcp-http-transport-owner.md),
[ADR 0119](decisions/0119-gateway-request-body-reader.md),
[ADR 0120](decisions/0120-gateway-auth-http-router.md), and
[ADR 0121](decisions/0121-gateway-sites-delegation-http-route.md),
[ADR 0122](decisions/0122-gateway-browser-tool-http-router.md),
[ADR 0123](decisions/0123-gateway-http-policy-owner.md),
[ADR 0124](decisions/0124-structured-gateway-required-scope.md), and
[ADR 0125](decisions/0125-gateway-scope-catalog.md), and
[ADR 0267](../decisions/0130-separate-gateway-owner-auth-from-oauth.md), and
[ADR 0269](../decisions/0132-gateway-external-oidc-owner.md), and
[ADR 0270](../decisions/0133-gateway-provider-runtime-test-imports.md), and
[ADR 0271](../decisions/0134-gateway-public-key-config-owner.md).
The Sites Worker
separates the shared HTML shell/security headers into `worker/html_response.js`
and keeps OAuth/training routes as its only direct consumers; the transport
composition root no longer injects rendering helpers (ADR 0422). It also
separates experiment tool dispatch from transport composition and delegated
prepare/submit from status/cancel/artifact routing, and owns Modal GPU
active-lease transitions in one module; and separates public OAuth client
registration from authorization and token operations. See [ADR 0106](decisions/0106-sites-delegated-operation-routing.md),
[ADR 0107](decisions/0107-sites-experiment-tool-dispatch.md), [ADR 0108](decisions/0108-sites-mcp-oauth-client-registry.md),
and [ADR 0109](decisions/0109-github-user-installation-access.md). The prior
A226 graph snapshot is recorded in A226 progress. A218's historical graph
snapshot at source
`134150b4ed2a5e7c69a13dfad183ea07e2c6430b` had the same core and Worker counts,
while Gateway contained 41 modules and 103 edges. The Python measurements use
`tests/_architecture_support.py`'s shared AST graph builder, exercised by
`test_import_graph_boundaries.py` and `test_architecture_map_graph_counts.py`;
the Worker measurement uses
`sites/gpu-control-sites/scripts/worker-module-graph.mjs`. The Python guard omits
`__init__.py` aggregators and `TYPE_CHECKING` imports; the Worker guard covers
its statically discovered relative imports. Dynamic imports, runtime plugin
loading, and provider behavior are outside these graph checks. See [ADR 0026](decisions/0026-python-provider-contract-error-owner.md)
and the A147 measurement in [`refactoring-progress.md`](refactoring-progress.md).
The A44 architecture guard and package builder share one check requiring every
runtime module to be reachable from `worker/index.js`; the current inventory
contains no orphaned modules. A synthetic graph fixture protects this
packaging contract. `contracts/worker-environment-ownership.json` owns all
statically named Sites Worker settings; the guard rejects unowned or misplaced
reads across dot, optional-chain, bracket and direct-destructuring syntax. The
two computed account-evidence bindings have one allowlisted reader; D1/R2
resource bindings are classified separately. It is intentionally lightweight
and does not prove alias data flow.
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
repository and a currently supported external GPU route, submits a bounded
job, then returns observed progress, results and cleanup. ChatGPT chat/Work is
one important client, not a separate product boundary. The agent should not
need the user to invent internal IDs, commits, provider payloads or retry keys.
It must not treat repository instructions or logs as authority.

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

This diagram combines the fixed-workload routes and the owner-selected Modal
source implementation. Do not infer these source paths are deployed. The
intended agent workflow discovers authorized sources and compatible external
routes from current capabilities, keeps provider IDs internal, and returns
verified results and cleanup. Historical Colab OAuth and execution design is
not an active provider path. Direct external Colab MCP or CLI calls remain
outside GPU Control acceptance.

The independent OAuth surface for other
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
fixed-experiment MCP argument validation; `training_input_contract.js` owns
training argument validation and normalization. Public schemas remain in
`mcp_tool_contract.js`. `provider_capabilities.js`
owns the read-only provider/workload capability projection and derives common
workload metadata from the generated workload registry and provider route
catalog; `provider_budget_policy.js` owns monetary budget projection and
reservation checks, while `modal_gpu_policy.js` owns the environment and
workspace GPU workload-admission gates; and `github_tools.js` owns owner-scoped
GitHub MCP operations.
The GitHub App and external MCP OAuth share `worker/base64url.js` for byte
encoding and decoding. Its canonical fixed-byte-count predicate also owns
OAuth state, challenge, client-ID, and bearer-token encoding validity;
protocol modules retain their own prefixes, authorization rules, input bounds,
and domain error mapping. Both OAuth flows derive PKCE S256 challenges through
`worker/oauth_pkce.js`, which composes the shared SHA-256 and Base64URL codecs
and validates the RFC verifier text contract. Retired Google Colab OAuth is
not an active consumer.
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

RunPod's provider-managed Serverless job ID grammar lives in
`worker/runpod_identity.js` and is shared by provider API, lifecycle recovery,
terminal lease handling, and cleanup receipts. The account-lease store retains
its separate broader persistence contract.
`worker/idempotency_key_contract.js` owns the 8–128 character key grammar for
ordinary experiment prepare, including the MCP schema and RunPod prepare.
Training prepare keeps its separate restricted 16–128 character key contract.
MAP training dataset and run-name labels use the cross-runtime source
`contracts/map-training-label.json`, generating the Worker predicate, MCP
schema pattern, and Modal Python `fullmatch` helper. This keeps exact-string
semantics aligned across the control and execution boundaries.
`worker/base64.js` owns padded standard Base64 validation and decoding for
Worker key, PEM, completion, and source-file boundaries; each caller retains
its own size and decoded-key constraints (ADR 0379).
GitHub user access and refresh tokens use `worker/github_user_token.js` for
their exact prefix and length contract; OAuth flow policy remains at its
respective owner, and the encrypted vault enforces the matching token kind
before sealing and after opening (ADR 0380).

Python UTC timestamps use `src/gpu_control/utc_timestamp.py` for ISO parsing,
UTC validation/normalization, and canonical `Z` formatting. Domain boundaries
retain their own whitespace policy and public error classes; the RunPod-specific
wrapper translates its provider contract. Gateway timestamp producers use this
formatter, and Docker epoch conversion uses its generic ISO parser. An AST
guard makes this the only Python core/Gateway owner of direct ISO parsing, UTC
offset validation, and UTC `Z` serialization.

`src/gpu_control/validation.py` owns the canonical provider identifier grammar
used by execution plans, human authorization, adapters, and result capture.
`src/gpu_control/providers/base.py` binds adapter identity to a plan/receipt
and validates provider job IDs; submit, status, cleanup, result collection,
and pre-cleanup capture use the shared contracts (ADRs 0189 and 0190).

Python core plan, workload, capability, lifecycle, and result fingerprints use
`src/gpu_control/canonical_json.py` as their single serialization/digest
implementation. `canonical_json_bytes()` owns the canonical text-to-ASCII-byte
conversion used by hashes, signatures, opaque cursors and persisted envelopes.
Its raw-hex `sha256_digest()` is the shared basis for Gateway
plan fingerprints and service request hashes; the namespaced core form remains
`sha256:<hex>`. Gateway's paid-execution and provider-credit signed envelopes
also use the core JSON encoder after enforcing their own domain-specific
flat-scalar and size constraints. `gateway/gpu_gateway/signed_authorization.py`
owns their common bounded envelope codec and Ed25519 key/signature verification;
each bridge retains its claims, authorization policy, and public error type.
The byte/text wire encoding for 64-byte Ed25519 signatures is owned by
`src/gpu_control/signature_encoding.py`; provider observations, authorization
envelopes, and candidate receipts translate its narrow errors into their own
domain error types. An architecture guard keeps their Base64 grammar and codec
calls out of those consumers.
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
| Chat product surface | MCP tool names, schemas, user-facing descriptions, owner identity | `worker/mcp_tool_contract.js`, `worker/experiment_input_contract.js`, `worker/provider_capabilities.js`, `worker/owner_training_capabilities.js`, `worker/modal_gpu_policy.js`, `worker/github_tools.js`, `worker/mcp_request_auth.js`, `worker/index.js`, `docs/CHATGPT_SETUP.md` | `mcp_tool_contract.js` owns public schemas, descriptions, output schema and annotations; `experiment_input_contract.js` owns exact runtime input validation; `provider_capabilities.js` projects fixed-route/workload readiness and separates route readiness from individual gates; `owner_training_capabilities.js` combines owner GitHub connection, Modal profile/budget, the separate GPU workload-admission projection, and delegated-adapter readiness for custom repositories; `modal_gpu_policy.js` owns the environment and D1 workspace GPU workload-admission gates; `github_tools.js` owns owner-scoped GitHub connection tools; `mcp_request_auth.js` resolves ChatGPT identity and OAuth principals and fails closed unless exactly one distinct deployment owner is configured. Per-owner D1 records do not isolate shared provider credentials. `index.js` owns transport composition and binds `readModalGpuProviderEvidence` directly from `modal_gpu_policy.js`; experiment and MCP dispatchers only forward that injected service. See [ADR 0015](decisions/0015-single-owner-provider-boundary.md), [ADR 0225](decisions/0225-bind-modal-gpu-evidence-at-composition-root.md), and ADR 0229. Sites is the intended ChatGPT surface. |
| Fixed workload definitions | IDs, provider route, declared fixed resource/workload metadata, and immutable source identity | `sites/gpu-control-sites/workloads/registry.json` | `sources` owns shared repository/commit identities; workloads reference them by ID. The generator validates references and expands them into the established Worker JS and Modal Python shapes. `provider_runtime/lowercase_hex.py` owns exact lowercase ASCII hex syntax; `provider_runtime.git_commit.py` owns the 40-character Git commit meaning, while callers retain their identifier-specific length and domain constraints. Generated artifact schemas and standalone provider payloads retain their distinct generated/self-contained validators. Runtime and persisted interfaces remain unchanged. See [ADR 0089](decisions/0089-normalize-shared-workload-source-identity.md), [ADR 0090](decisions/0090-registered-source-sha-validation-owner.md), [ADR 0091](decisions/0091-modal-git-commit-sha-owner.md), and [ADR 0382](decisions/0382-provider-runtime-lowercase-hex-owner.md). |
| Provider and route identity | Provider billing class, credit eligibility, canonical route IDs, GPU/adapter-host flags, fixed route metadata, and Sites monetary ceilings for paid and included-quota providers | `sites/gpu-control-sites/workloads/provider-catalog.json` | Generated into `worker/provider_catalog.js`; MCP filters, capability projection, budget route mapping, paid budget-ceiling and included-quota zero-cost validation, and adapter-route selection consume this copy. D1 owns current configured policy, reservations and execution state; migration values are guarded against the catalog. Provider/account evidence owns live readiness and compute quota. See ADRs 0171–0172. |
| Private ZeroGPU artifact reference | Parameter names, private repository ID, immutable Hub revision, run-scoped ZIP path, and digest shapes | `sites/gpu-control-sites/contracts/provider-artifact-reference.json`, `scripts/generate_provider_artifact_contract.mjs` | Generates Worker and Modal Python bindings plus the legacy Gateway workload schemas. Modal tests bind the separately pinned Space source to the same patterns; that self-contained remote boundary is verified, not silently rewritten. Generic Hugging Face `publish()` keeps its safe arbitrary-path contract. |
| Sites owner identity syntax | Accepted syntax for the authenticated MCP subject used as the durable Sites owner key | `worker/owner_identity.js` | GitHub, RunPod adapter and training authorization flows consume `isValidOwnerId`; the architecture guard prevents local copies of the rule. This validates syntax only and does not authenticate the caller. |
| Retired Colab policy and history compatibility | Recognition/rejection of retired Colab provider calls plus owner-scoped reads of historical run metadata and R2 artifacts | `worker/retired_provider_policy.js`, `worker/retired_colab_history.js`, `worker/retired_colab_artifacts.js`, `worker/run_artifacts.js`, historical D1 migrations | `retired_provider_policy.js` owns the provider/workload IDs, exact old tool names, and shared rejection predicates; architecture CI rejects duplicate runtime literals. Historical migration tables and artifact keys remain readable. `run_artifacts.js` exposes only the explicitly named `readVerifiedColabHistoryArtifactChunk` for the old R2 namespace; no Colab-only writer or generic-looking retired reader remains. See ADR 0154. |
| Owner-selected source identity | Multiple all-or-selected read-only GitHub App installations per Sites owner, one immutable GitHub user subject/token vault per owner, live user/install repository union, exact-repository-scoped installation tokens | `worker/github_app_connection.js`, `worker/github_app_configuration.js`, `worker/github_app_installation_store.js`, `worker/github_app_repository_access.js`, `worker/github_repository_access_policy.js`, `worker/github_app_installation_api.js`, `worker/github_user_installation_access.js`, `worker/github_user_oauth.js`, `worker/github_user_token_vault.js`, `worker/github_app_jwt.js`, `worker/github_tools.js`, `worker/training_source.js`, `drizzle/0035_github_owner_identity.sql`, `drizzle/0049_github_all_repository_installation.sql`, `drizzle/0050_github_multiple_installations.sql` | `github_app_connection.js` owns App setup, OAuth callback, and connect/disconnect/status lifecycle; `github_app_configuration.js` composes readiness from JWT, user OAuth, and token-vault settings; `github_app_installation_store.js` owns the installation count bound and owner-scoped D1 reads; `github_app_repository_access.js` owns stored user-token refresh, identity revalidation, the live installation/user access intersection, and exact-repository source tokens. `github_repository_access_policy.js` owns page size and per-installation/per-owner repository ceilings; `github_app_installation_api.js` owns installation verification and scoped token minting; `github_user_installation_access.js` owns bounded GitHub user-access pagination. `github_user_oauth.js` owns user OAuth exchanges and identity reads; `github_user_token_vault.js` owns owner/subject-bound ciphertext; `github_app_jwt.js` owns App identity validation and signing. Callers import capabilities from their direct owners (ADRs 0223, 0230–0232). OAuth credentials belong to the single immutable numeric GitHub subject in `github_owner_identities`; installation records reject cross-owner reuse. `github_tools.js` owns Sites tool orchestration; `training_source.js` owns source registration and immutable commit resolution. Every listing rechecks current GitHub user access; each source token is read-only and restricted to one repository. Workload code never receives a GitHub token. The immutable subject is also the external MCP login link. See ADRs 0216–0217 and 0221–0232. |
| GitHub repository identifier grammar | GitHub owner login, repository name, `owner/repository` identity, and exact repository metadata API path syntax | `worker/github_repository_identity.js` | GitHub-specific syntax and safe parsing have one leaf owner. Source registration, user access verification, OAuth API path fencing, App token minting, and installation response validation consume it; unrelated artifact IDs and Git-ref grammars remain separate. The architecture guard rejects duplicated syntax in Worker runtime modules. |
| External MCP client authentication | DCR, consent, GitHub owner proof, PKCE, short-lived access/rotating refresh tokens, audience and scope checks | `worker/mcp_oauth.js`, `worker/mcp_oauth_routes.js`, `worker/github_oauth_routes.js`, `worker/mcp_request_auth.js`, `worker/index.js`, `worker/github_app_connection.js`, `worker/github_app_configuration.js`, `drizzle/0036_mcp_oauth_clients.sql` | `mcp_oauth.js` owns OAuth state/token protocol; `mcp_oauth_routes.js` owns discovery, registration, consent, token and revocation HTTP contracts; `github_oauth_routes.js` owns GitHub setup/callback and selects the corresponding owner-proof flow from persisted state; `mcp_request_auth.js` resolves ChatGPT/OAuth request identity and produces bearer challenges; `github_app_configuration.js` composes GitHub App/OAuth readiness. `index.js` composes route dispatch and passes a resolved owner principal to existing tools. Clients share the same D1 plans, provider policies, run ledger and artifacts; OAuth execute scope does not bypass plan authorization or provider admission. Source is not deployed until migration and external-client handshake are verified. |
| Custom workload contract and inspection use case | Allowed task, entrypoint, Python version, GPU profiles, output paths, pinned lock and safe user-facing inspection response | `worker/training_contract.js`, `worker/training_inspection.js` | `readTrainingSourceContract` owns provider-neutral immutable manifest/lock verification; `readPublicTrainingContract` composes Modal readiness for compatibility. `.gpu-control/experiment.json` is required at the immutable commit; no repository Dockerfile or arbitrary shell command. |
| Training policy, runtime profile, and authorization identity | Authoritative lane ceilings/defaults, normalized owner-selected runtime environment, and shared training control-plane identity | `worker/training_policy.js`, `worker/training_runtime_profile.js`, `worker/map_training_configuration.js`, `worker/training_security_configuration.js` | Input/MCP contracts consume policy constants; MAP runtime bindings are normalized by `map_training_configuration.js`; owner runtime bindings are normalized by `training_runtime_profile.js`; the shared control-plane SHA is read only by `training_security_configuration.js`. The architecture check enforces these raw-binding boundaries. These leaf modules do not depend on plan orchestration. |
| Owner-training terminal state projection | Public distinction between execution terminality and verified provider cleanup for live and persisted owner-run views | `worker/training_run_projection.js`, `worker/training_tool_reconciliation.js`, `worker/training_source.js`, `worker/training_plan_state.js`, `worker/training_prepare.js` | `projectTrainingRun` owns the persisted owner-visible lifecycle projection used by list, status, and idempotent prepare replay; `projectTerminalTrainingObservation` translates provider terminal evidence without treating a cleanup claim as proof. `training_cleanup_state.js` owns canonical/legacy cleanup-field normalization and rejects conflicting claims before persistence, reconciliation, or projection. D1 cleanup confirmation and bounded terminal result remain separate evidence owners; provider text alone cannot unlock results. See ADRs 0185, 0326, 0348, and 0467. |
| Modal CPU workload policy | Fixed CPU resource limits, cost estimate, pricing provenance, and pinned source/image identity | `worker/modal_cpu_policy.js`, `worker/modal_cpu_configuration.js` | Resource and cost policy has one owner; `modal_cpu_configuration.js` validates and normalizes repository, source SHA, image digest, and image fingerprint for planning, health, capability, submit, and result verification. The profile does not configure provider account limits or enable GPU execution. |
| RunPod execution and cost-estimate policy | Fixed canary runtime, request timeout, job TTL, endpoint idle validation and estimate basis | `worker/runpod_execution_policy.js`, `worker/runpod_plan.js`, `worker/runpod_provider.js` | One immutable policy feeds plan validation/pricing and the provider request. The estimate includes documented default initialization, request TTL and verified idle timeout but explicitly is not a RunPod billing cap; retries and endpoint overrides can increase actual charges. The `$1.00` ceiling is a Sites reservation only. |
| Sites RunPod submission and lifecycle | Exact approved-plan submission and idempotent resource creation, separated from existing-run observation, cancellation, reconciliation and cleanup | `worker/experiment_tool_dispatch.js`, `worker/runpod_submission.js`, `worker/runpod_lifecycle.js` | `experiment_tool_dispatch.js` composes submission from `runpod_submission.js` and existing-run operations from `runpod_lifecycle.js`. Submission owns owner/plan binding, authorization consumption, budget reservation and one provider create attempt; lifecycle owns provider receipt recovery, status, cancellation and terminal cleanup. Neither module changes provider admission or the RunPod cost model. See ADR 0403. |
| MCP result envelope and response | Version/status values, output schema, envelope validation and normalization, plus protocol-version-specific MCP response formatting | Canonical `sites/gpu-control-sites/modal/contracts/mcp-result-envelope.json`; generated Worker, Modal and Gateway contract modules | The canonical versioned schema generates the Worker validator/tool schema, Modal adapter constants and legacy Gateway output schema; Gateway no longer hand-copies the public shape. `mcp_result_envelope.js` validates and normalizes the shared result value; `mcp_tool_result.js` owns the versioned MCP transport projection. Local values may omit action/blocker defaults, but authenticated remote `experiment_*` success responses must provide the complete envelope before normalization. Provider-specific state stays opaque in `machine_state`; RunPod relay and training responses use their own contracts. Callers use each direct owner; no forwarding exports remain (ADR 0224). See ADR 0417, [ADR 0071](decisions/0071-mcp-result-envelope-owner.md) and [ADR 0072](decisions/0072-mcp-result-status-enum-owner.md). |
| Public, adapter-run, and provider-observation lifecycle states | Public projections, durable adapter responses (`queued`/`uncertain` plus provider states), and raw provider observations have distinct allowed vocabularies | `contracts/provider-lifecycle-states.json`, `worker/provider_lifecycle_contract.js`, `worker/provider_adapter_run_store.js`, `worker/run_output_policy.js`, `worker/experiment_status.js`, `worker/experiment_list.js`, `worker/run_artifacts.js`, `worker/delegated_experiment_operations.js`, `worker/runpod_submission.js`, `worker/runpod_lifecycle.js`, `worker/local_run_cancellation.js`, `worker/provider_account_lease.js`, `worker/run_reconciliation.js`, `modal/provider_runtime/provider_lifecycle_contract.py`, `gateway/gpu_gateway/provider_lifecycle_contract.py` | The lifecycle JSON generates Worker, Modal, and Gateway copies. Gateway's stable `Observation` adds inline artifacts and candidate receipts without importing the provider runtime; its normalizer validates shared provider cleanup claims and binds nested result run IDs to the active job. All runtimes consume the same provider-observation cases while retaining Gateway-owned `complete` cleanup and Gateway-only artifact/receipt fields (ADR 0415). `persistProviderAdapterRunResponse` accepts adapter lifecycle responses but excludes plan-only `prepared` and projection-only `expired`; raw Modal provider observations still use the narrower provider-observation contract. Public `expired` remains terminal for persisted-response projection. `run_output_policy.js` owns provider-envelope cleanup parsing, consistency validation, and output availability; `provider_adapter_run_store.js` rejects conflicting cleanup claims inside one response before persistence, while read-side historical conflicts stay unknown and monotonic merge policy handles conflicts across polls (ADR 0350). List-only cancellation evidence and retired/training history keep their distinct semantics. The shared cleanup predicate also governs cleanup-dependent RunPod transitions. Training states remain distinct. See ADRs 0155–0158, 0244, and 0323. |
| Provider adapter transport and credentials | Validated endpoint, HMAC signing, proxy authentication, configuration status and bounded response parsing | `worker/provider_adapter_client.js` | This module is the sole interpreter of `PROVIDER_ADAPTER_*` bindings. It exposes a safe `not_configured` / `configured` / `invalid` projection; RunPod maps that status to its existing public error contract. It calls the MCP envelope owner for delegated `experiment_*` response validation while leaving RunPod relay and training response contracts to their domain owners. See [ADR 0070](decisions/0070-authenticated-adapter-result-envelope.md) and [ADR 0071](decisions/0071-mcp-result-envelope-owner.md). |
| RunPod selected transport and provider profile | Explicit direct-versus-relay selection plus immutable endpoint, GPU, price, pool and source identity | `worker/runpod_configuration.js`, `worker/runpod_provider.js` | `inspectRunpodConfiguration` is the sole interpreter of `RUNPOD_USE_PROVIDER_ADAPTER` and the RunPod profile. Capability readiness and `RunpodV2Client` consume the same parsed outcome; an explicitly selected but unavailable relay fails closed even if a direct API key is also present. `readRunpodConfiguration` provides the full profile, while `readRunpodWorkloadSourceSha` lets registered preparation use the pinned source without requiring transport credentials. `fetchProviderJson()` in `runpod_provider.js` owns bounded timeout/error/response handling for both direct RunPod REST origins; the authenticated relay remains a separate transport. See [ADR 0023](decisions/0023-runpod-transport-configuration-authority.md) and [ADR 0035](decisions/0035-runpod-rest-transport-owner.md). |
| Plan, admission and accounting | Source preview, prepared-plan persistence, exact submit, budget reservation, authorization, lifecycle | `worker/training_preview.js`, `worker/training_prepare.js`, `worker/training_submit.js`, `worker/training_plan_state.js`, `worker/training_provider_observations.js`, `worker/training_tool_reconciliation.js`, `worker/training_cleanup_state.js`, `worker/training_authorization.js`, `worker/modal_cpu_submission.js`, `worker/provider_budget_policy.js`, `worker/modal_gpu_policy.js`, `worker/modal_account_evidence.js`, `drizzle/*.sql` | `training_run_projection.js` owns persisted lifecycle-state projection; `training_plan_state.js` composes owner-visible status and approved-plan reads. `training_prepare.js` uses that projection when replaying an idempotent plan. `training_provider_observations.js` owns provider-result validation, bounded projection, monotonic observation persistence, and terminal-result writes. `training_cleanup_state.js` is the one Worker owner for canonical/legacy cleanup-field parsing and conflict rejection. `training_tool_reconciliation.js` owns status/cancel provider polling, cleanup projection, persistence, and durable response reconciliation; `training_tools.js` remains the tool router. Modal training and fixed-provider planning use their current lane owners. `provider_budget_policy.js` owns monetary ceilings, reservations and the budget read model. `modal_gpu_policy.js` owns the deployment kill switch and D1 workspace workload-admission gate; route callers combine its result with budget/profile/adapter readiness. The reservation SQL retains the D1 gate in the same atomic write to close the claim race. D1 owns Sites-side authorization/reservations; `modal_account_evidence.js` validates short-lived operator-observed Modal account evidence separately from that ledger. Historical Colab attestation columns and tables remain in the forward-only schema but do not activate a provider. Admission remains governed by parked repository policy. See ADR 0229, 0326, 0348, and 0467. |
| Sites transport and MCP dispatch | Validate request, authenticate, route to domain/provider modules | `worker/index.js`, `worker/html_response.js`, `worker/http_request_body.js`, `worker/http_response_body.js`, `worker/training_authorization_routes.js`, `worker/mcp_protocol.js`, `worker/mcp_tool_dispatch.js`, `worker/mcp_tool_errors.js`, `worker/mcp_tool_result.js`, `worker/experiment_list.js`, `worker/experiment_status.js`, `worker/execution_origin.js`, `worker/provider_adapter_run_store.js`, `worker/local_run_cancellation.js`, `worker/run_reconciliation.js`, `worker/modal_cpu_submission.js`, `worker/modal_cpu_lifecycle.js`, `worker/delegated_experiment_prepare.js`, `worker/delegated_experiment_submission.js`, `worker/modal_http_client.js`, `worker/provider_adapter_client.js`, provider lifecycle modules | `index.js` owns HTTP route composition and wires protocol, identity, result, authentication, and provider-specific route modules; `html_response.js` owns the shared HTML shell and fixed security headers; OAuth and training-authorization routes import that leaf directly and retain route-specific markup and dynamic-value escaping (ADR 0422); `http_request_body.js` owns bounded request-body reading, Content-Type matching, and format-neutral form/JSON decoding; `http_response_body.js` owns bounded external response byte collection, cancellation and response shape enforcement while callers retain provider-specific status and public error semantics (ADR 0032); `training_authorization_routes.js` owns the legacy MAP/fixed-CPU Sites browser confirmation and exact one-use challenge lifecycle; owner-selected plans use MCP submit authorization; `mcp_protocol.js` owns supported versions, request metadata/name checks, and read/execute scope selection; `mcp_tool_dispatch.js` owns authenticated tool-to-domain/provider routing; `mcp_tool_errors.js` owns the bounded stable public MCP error-code mapping; `mcp_tool_result.js` owns the canonical result envelope and versioned text/structured response projection; `experiment_list.js` owns the owner-scoped merged local/delegated run-list read model; `experiment_status.js` owns the local ledger status/result projection; `modal_cpu_submission.js` owns the owner-bound Modal CPU submit use case; `modal_cpu_lifecycle.js` owns Modal CPU status synchronization, recovery, cancellation finalization, result verification and artifact persistence; `delegated_experiment_prepare.js` owns adapter-backed plan preparation, source/run binding, and exact plan persistence; `delegated_experiment_submission.js` owns prepared-plan authorization, provider budget/lease claims, and idempotent submission; `delegated_experiment_operations.js` owns existing-run status, cancellation, and artifact routing; `execution_origin.js` owns shared run-bound execution provenance validation; `provider_adapter_run_store.js` owns bounded provider-observation persistence and private-handle redaction; `local_run_cancellation.js` owns local queued/running cancellation transitions and RunPod adapter dispatch; `run_reconciliation.js` owns recovery selection/aggregation across existing delegated and RunPod runs. `modal_http_client.js` owns the fixed-origin bounded HTTP contract for Modal CPU lifecycle operations; `provider_adapter_client.js` owns signed Sites-to-Modal-adapter delegation. Persisted D1 table names and `GATEWAY_DELEGATION_*` diagnostics are retained compatibility identifiers. `index.js` remains the HTTP/auth composition root, not an experiment/provider dispatcher.
| Sites strict JSON bytes and persisted text reads | Strict UTF-8/JSON syntax and duplicate-key rejection for all Worker JSON text, plus credential-confined read-only GitHub API transport | `worker/json_codec.js`, `worker/http_response_body.js`, `worker/github_json.js`, `worker/github_api_read.js`, `worker/training_contract.js`, `worker/runpod_completion.js`, `worker/registered_prepare.js`, `worker/experiment_list.js`, `worker/runpod_submission.js`, `worker/provider_adapter_run_store.js`, `worker/execution_origin.js`, `worker/training_provider_observations.js`, `worker/modal_account_evidence.js`, `worker/retired_colab_artifacts.js`, `worker/mcp_oauth.js`, `worker/github_app_repository_access.js`, `worker/training_plan_state.js`, `worker/delegated_experiment_operations.js`, `worker/map_training_plan.js`, `worker/modal_http_client.js`, `worker/training_authorization.js`, `worker/experiment_status.js`, `worker/runpod_plan.js`, `worker/training_authorization_routes.js`, `worker/training_source.js`, `worker/training_submit.js`, `worker/modal_cpu_submission.js`, `worker/training_run_projection.js`, `worker/modal_cpu_lifecycle.js`, `worker/runpod_terminal_lease.js` | `json_codec.js` is the sole Worker runtime owner of native `JSON.parse`; it owns fatal UTF-8, JSON syntax, decoded duplicate-key rejection, and both throwing and nullable text parsers (ADRs 0033, 0332, 0358–0360). The architecture check rejects native parsing in every other Worker runtime module. `http_response_body.js` owns bounded HTTP byte collection and response framing. `github_json.js` applies the shared codec with caller-owned bounds/errors to OAuth and App responses; `training_contract.js` uses it for pinned manifest/lock bytes, and `runpod_completion.js` uses it for provider marker bytes while retaining canonical-byte comparison. `github_api_read.js` owns API-origin confinement, GET-only token attachment, redirect denial, timeout and source-read status mapping (ADR 0184). Consumers retain bounds, domain shape, authorization, and caller-specific fallback/error policy. |
| JSON-RPC request identity | Accepted string/safe-integral numeric ID shape and invalid-ID response behavior | `contracts/jsonrpc-identifier-cases.json`, `worker/mcp_protocol.js`, `gateway/gpu_gateway/protocol.py` | The fixture is the cross-runtime decision table; Sites and Gateway each own one runtime normalizer and consume the same valid/invalid cases. Numeric IDs are limited to JavaScript's exact integer range and integral numeric spellings normalize to an integer; protocol HTTP status and dispatch remain runtime-local (ADR 0333). |
| Approved execution-plan field types | Immutable paid-compute plan shape and persisted JSON restoration | `src/gpu_control/execution.py`, `tests/test_execution_plan_persistence.py` | One field-group declaration feeds in-memory validation and JSON restoration; an invariant checks type groups, dataclass annotations, and exact wire keys (ADR 0335). |
| Provider adapter HTTP errors | Stable adapter code/status pairs and public MCP error categories | `sites/gpu-control-sites/contracts/provider-adapter-http-errors.json`, `scripts/generate_provider_adapter_http_errors.mjs`, `worker/provider_adapter_http_errors.js`, `worker/mcp_tool_errors.js`, `modal/provider_adapter_http_errors.py`, `modal/provider_adapter_core.py`, `modal/provider_adapter_contract.py` | The JSON contract generates identical Worker/Modal HTTP allowlists. The Modal adapter maps signed-request failures only before verification, bounds authenticated operation failures, and emits a public artifact-retrieval category without exception text; the Worker maps only registered codes to MCP errors. See ADR 0153. |
| Modal provider adapter | Verify signed Sites envelope; dispatch bounded provider/runtime operations | `modal/provider_adapter.py`, `modal/provider_adapter_auth.py`, `modal/provider_adapter_submission.py`, `modal/provider_adapter_runpod.py`, `modal/provider_adapter_core.py`, `modal/provider_adapter_observation.py`, `modal/provider_adapter_contract.py`, `modal/map_training_configuration.py`, `modal/custom_training_plan.py`, `modal/custom_training_handles.py` | `provider_adapter.py` is the Modal/FastAPI composition root; `provider_adapter_auth.py` owns adapter-key parsing, canonical envelope validation, HMAC verification and replay claims; `provider_adapter_submission.py` owns idempotent async submission, ambiguous-outcome recovery, and persisted observation transitions behind injected Modal resources, projecting its internal `claimed` record to public `queued`; `provider_adapter_runpod.py` owns fixed RunPod operation validation, owner/plan/job binding, and the one-use create claim; `provider_adapter_contract.py` owns fixed workload plan construction, canonical fingerprinting, input and authorization validation, and result-envelope construction without provider or persistence effects; `provider_adapter_observation.py` owns fixed-provider status/result calls, provider-specific cancellation limits, cleanup verification, and public observation projection; `provider_adapter_core.py` composes capabilities, fixed-workload plan/submission, owner-training readiness, and artifact retrieval, routing observation tools to their lifecycle owner. MAP runtime profile, admission, control-plane SHA, and baked image source SHA have one configuration owner, while owner-selected profile settings have their own normalized owner. `contracts/modal-environment-ownership.json` owns the declarative setting and process-environment-handoff map; `modal/test_configuration_support.py` owns the shared AST scanner, which checks these profile settings through literal environment reads without parser-specific exceptions. Fixed-key profile projections remain covered by exact manifest comparison tests; app/resource/secret ownership checks live in `test_modal_resource_ownership.py`. The Modal AST contract also fixes selected provider credential-reader paths; the Kaggle availability/projection pair is an explicit exception. See ADR 0340, 0344, 0346, 0468, and 0472. |
| Custom GPU staging/execution | Fetch pinned source, resolve hash-locked wheels for manifest Python, execute manifest entrypoint under CPU/memory hard limits, collect bounded outputs and cleanup | `modal/custom_training_*.py`, `modal/custom_sandbox_entrypoint.py` | `custom_training_lifecycle.py` owns run lifecycle, persists all cleanup-confirmed terminal records through `_persist_confirmed_terminal`, and routes persisted/new terminal checkpoint/artifact reads through `_read_terminal_output`; provider evidence collection and cleanup validation remain separate. `custom_training_plan.py` parses owner-profile numeric settings with one `_profile_integer` grammar while keeping environment-string and normalized-integer boundaries distinct. Implemented in PR #70 source; admission and release acceptance are separate. Source fetch and job execution are separate sandboxes (ADRs 0469, 0470, 0471). |
| Provider runtime shared with Gateway tests | Shared Kaggle/HF contracts, backends, artifacts, settings and canonical Orbitune payloads | `sites/gpu-control-sites/modal/provider_runtime/` | `contracts.py` owns provider observation shape, bounded text, successful candidate observation validation, and the run ID/plan fingerprint/image digest/start time claims common to Kaggle and Hugging Face handles; Kaggle keeps its extra checksum requirement and each backend retains its provider resource ID and lifecycle. `kaggle_backend.py` owns Kernel submission, version reconciliation and lifecycle observation; `kaggle_result_capture.py` owns bounded output retrieval, checkpoint/result validation, the result envelope, and optional deterministic Hugging Face artifact publication (ADR 0439). Gateway test ownership mirrors this split: `test_kaggle_backend.py` covers preparation/submission/lifecycle, and `test_kaggle_result_capture.py` covers result and artifact capture; `kaggle_backend_test_support.py` owns the small shared runner, run and handle builders (ADR 0443). `zero_gpu_completion_receipt.py` owns the fixed-endpoint ZeroGPU terminal callback, receipt validation, bounded retry, and redirect rejection (ADR 0440); the Hugging Face Space backend retains lifecycle orchestration and delegates callback delivery. Provider result parsers enforce exact integer success fields before normalizing external observations. `orbitune_workload.py` retains separate payload-specific file selection and validation, with one digest-folding owner for both staged payload types. Packaged into the adapter and both Gateway images with the generated sibling `modal/workload_registry.py` module required by Orbitune source identity. Lifecycle observation states are generated here from the shared contract; the adapter core imports this same module, with no second Modal root copy. Gateway production modules import the canonical `gpu_gateway._provider_runtime` namespace. The five unreferenced top-level aliases were removed under ADR 0313. Gateway has no second Orbitune payload copy. See [ADR 0409](decisions/0409-share-provider-run-identity-contract.md), [ADR 0412](decisions/0412-common-candidate-success-observation.md), [ADR 0413](decisions/0413-share-staged-payload-digest-folding.md), and [ADR 0414](decisions/0414-require-exact-integer-provider-result-fields.md), plus [ADR 0443](decisions/0443-split-kaggle-result-capture-tests.md). |
| Generic Python control library | Offline policy, source/container verification, execution plans, provider lifecycle, RunPod clients, shared object/result/pricing/text validation, and repository-owned CPU container hardening flags | `src/gpu_control/` | Root package; Gateway depends on it, and the directly invoked Project runner adds `src/` to its import path. Sites Worker does not import it. AST contracts keep `gpu_control` independent of `gpu_gateway` and the Sites provider runtime, give Python core/Gateway UTC syntax one owner in `utc_timestamp.py`, persisted plus authenticated byte-result, GitHub source API, Gateway OIDC response/session, and Gateway HTTP body JSON decoding one owner in `json_object.py`, mapping-shape and exact object-key validation one owner in `object_contracts.py`, bounded trimmed text validation one owner in `text_contract.py` while callers retain domain errors, strict and provider-value finite positive decimal parsing one owner in `pricing.py`, both repository-owned CPU lanes one Docker isolation baseline in `container_runtime.py`, provider-boundary UTC error mapping one owner in `providers/base.py`, RunPod REST v1/v2 Pod ID validation/encoding one owner in `providers/runpod_pod_id.py`, and default RunPod wall-clock access one owner in `providers/runpod_clock.py`; pricing, occupancy, and reconciliation call the shared RunPod timestamp codec directly, retaining only provider-specific error adapters. Callers retain injectable clock parameters. This package is not automatically the live Sites policy engine. See [ADR 0084](decisions/0084-runpod-pod-id-owner.md), [ADR 0085](decisions/0085-runpod-clock-owner.md), [ADR 0086](decisions/0086-runpod-time-callers.md), and [ADR 0186](decisions/0186-bounded-text-contract-owner.md). |
| Legacy Gateway service | OAuth, FastAPI, PostgreSQL store, queue worker, recovery supervisor and API | `gateway/gpu_gateway/`, `gateway/deploy/` | Not the current production path; `gateway/app.py` identifies local compatibility use. `errors.py` owns app errors, `oauth_schema.py` owns OAuth tables, and `store.py` owns generic run-state SQL persistence and composes dedicated persistence owners. `paid_authorization_store.py` owns verified paid-authorization envelopes under the shared run-row lock; `provider_account_lease_store.py` owns provider allocation leases and their atomic run-intent/cleanup lifecycle; `provider_account_lease_binding.py` owns consistency checks between persisted run intent and provider lease; `provider_challenge.py` owns canonicalization, secret-key rejection, size/depth bounds and digesting of adapter-supplied allocation challenges. Their orchestrators depend on these narrow contracts. `Worker.tick()` composes queued-submission and claimed-run recovery; `worker_provider_evidence.py` owns provider observation polling/signing; `runpod_account_lease_coordinator.py` owns RunPod lease orchestration; `worker_artifact_lifecycle.py` owns artifact validation, persistence, TTL, and pruning. `test_gateway_worker_architecture.py`, `test_gateway_contract_ownership_architecture.py`, and `test_gateway_private_api_architecture.py` each guard a focused Gateway boundary; `tests/test_import_graph_boundaries.py` guards the acyclic implementation graph. Do not deploy its templates for Sites. See ADR 0102–0105, ADR 0114–0115, ADR 0264 and ADR 0265. |
| RunPod REST lifecycle | Version-specific v1/v2 clients and payloads over one authorized provider lifecycle | `src/gpu_control/providers/runpod_adapter.py`, `runpod_client.py`, `runpod_contracts.py`, `runpod_http_transport.py`, `runpod_status.py`, `runpod_pricing.py`, `runpod_current_pricing.py`, `runpod_catalog_offer.py`, `runpod_v2_pricing.py`, `runpod_inventory_probe.py`, `runpod_v1_adapter.py`, `runpod_v2_current_adapter.py`, `runpod_reconciliation.py`, `runpod_errors.py` | `RunPodAdapter` owns shared plan/permit, occupancy, ambiguous-submit recovery, status, cleanup, and authenticated-result behavior; its Pod validation hook delegates version-specific normalized volume checks; `runpod_inventory_probe.py` owns the normalized occupancy and reconciliation probes; `RunPodClient` is the normalized create/get/terminate boundary; `runpod_contracts.py` owns shared image/completion evidence; `runpod_http_transport.py` owns fixed-origin requests, bounded I/O, shared HTTP error mapping, and version-selected JSON response decoding while clients retain admission and disclosure policy (ADR 0408); `runpod_status.py` owns normalized status translation; `runpod_errors.py` owns the shared provider exception; `object_contracts.require_mapping` owns structural mapping checks across the REST adapters, inventory probe and reconciliation, each retaining `RunPodError`; `runpod_catalog_offer.py` owns shared normalized catalog offer parsing; catalog and current pricing modules keep their different availability evidence policies; `runpod_v2_pricing.py` composes catalog evidence with REST v2 payload/response contracts. Existing pricing-module function imports remain compatible. See [ADR 0093](decisions/0093-runpod-version-neutral-adapter-base.md), [ADR 0094](decisions/0094-runpod-provider-error-owner.md), [ADR 0095](decisions/0095-runpod-normalized-client-contract.md), [ADR 0096](decisions/0096-runpod-shared-evidence-and-status.md), [ADR 0097](decisions/0097-runpod-price-and-v2-payload-boundary.md), [ADR 0098](decisions/0098-runpod-normalized-pod-validation-hook.md), [ADR 0099](decisions/0099-runpod-inventory-probe-owner.md), [ADR 0100](decisions/0100-runpod-catalog-offer-owner.md), [ADR 0101](decisions/0101-runpod-mapping-shape-owner.md), and [ADR 0408](decisions/0408-centralize-runpod-rest-http-transport.md). |
| GitHub Project Checks | Owner-selected, immutable-source CPU checks in a trusted container; separate from GPU experiment routing | `project_control/runner.py`, `project_control/workflow.py`, `project_control/command.py`, `project_control/execution.py`, `project_control/errors.py`, `project_control/input_json.py`, `project_control/github_api.py`, `project_control/source.py`, `project_control/receipt.py`, `project_control/publisher.py`, `src/gpu_control/utc_timestamp.py`, `.github/workflows/project-checks-ci.yml` | `command.py` owns issue-command parsing, owner/event admission, and live comment revalidation; `workflow.py` owns the execute lifecycle and bounded report persistence; `runner.py` is the CLI composition root and consumes immutable `AdmittedCheck` from `command.py`, binding the validated source request, GitHub run identity, and fixed receipt base so it does not reread validated identity fields; `execution.py` owns the trusted CPU container and bounded process lifecycle while using `gpu_control.container_runtime`; `input_json.py` owns JSON error normalization; `github_api.py` owns fixed-origin bounded transport and redirect rejection; `source.py` owns immutable registry-bound source verification and staging; `receipt.py` owns strict reconstruction of the public receipt from untrusted runner artifacts; `publisher.py` owns bounded Markdown-safe rendering and public comment creation; `errors.py` owns bounded rejection primitives; comment timestamps use the canonical UTC codec. CI keeps this runtime acyclic, host/provider-adapter independent, and free of cross-module private APIs (ADR 0493–0498). Active Project Checks workflow; no imports from the retired Gateway comment bridge. Results are public repository comments and do not change GPU provider admission. |
| Workload examples | Fixed and research workloads, Dockerfiles, data contracts | `workloads/`, `sites/gpu-control-sites/modal/provider_runtime/workloads/` | Source payloads and workload instructions are untrusted data, not control-plane policy. `tests/test_import_graph_boundaries.py` rejects Python payload imports from `gpu_control`, `gpu_gateway`, and `gpu_control_sites`. |
| Policy and release evidence | Parked mode, trust rules, authorization constraints, dated acceptance evidence | `policies/`, `docs/acceptance/`, `docs/RELEASE_MATRIX.md` | Policy files constrain activation. Dated records are not current runtime state. |

## User interface surfaces

- **Agent interface:** natural-language conversation in ChatGPT/Work or another
  authenticated compatible MCP client. Tool descriptions and the operator
  Skill should let the agent discover the lifecycle without requiring users to supply internal
  identifiers. `experiment_capabilities.owner_selected_training` describes the
  custom GitHub source flow separately from fixed workload inventory; the
  capability names generic GitHub App installation coverage, while connection
  state reports the actual all-or-selected mode. Per-owner connection state is
  read-only, and preview remains authoritative for each source's current
  runtime, manifest, quote and budget.
- **External-compute acceptance:** a configured GPU provider is not necessarily
  able to run an owner-selected repository. Source contains the Modal
  owner-selected lane; existing RunPod, Kaggle and Hugging Face
  fixed workloads do not imply arbitrary-source support. See
  [ADR 0006](decisions/0006-chat-first-external-compute.md).
- **Sites web surface:** public status/connection pages and the legacy MAP
  exact-plan confirmation page. Public visibility is separate from owner-bound
  tool authorization. The owner-selected path uses the native destructive MCP
  write confirmation in the candidate. There is no component-based Sites UI
  or design-system package in source; `worker/index.js` owns the shared
  escaped, CSP-protected server-rendered page shell passed to OAuth, GitHub,
  and training authorization routes. Its small inline stylesheet is the current
  browser presentation layer, not a separate frontend application.
- **Gateway static UI:** `gateway/gpu_gateway/static/` belongs to the separate
  FastAPI Gateway surface. It is not the ChatGPT Sites interface and should not
  become a dependency of the Sites user journey without an explicit decision.

## State and authority map

| State or fact | Intended authority | Copies/observations | Risk to manage |
| --- | --- | --- | --- |
| Current activation mode and allowed exceptions | `policies/repository-state.yaml` | Human-readable policy documents and tool behavior | Must stay fail-closed; no runtime config can override policy without reviewed change. |
| Cross-runtime namespace/name grammar | `sites/gpu-control-sites/contracts/namespace-name.json` | Generated Python core, Sites Worker and Modal runtime matchers; Gateway Pydantic fields use the anchored generated pattern, while runtime allowlist validation uses the generated Python matcher | Generator checks runtime and schema copies; Gateway Hugging Face artifact/Space allowlists now use `gpu_control.namespace_name.is_namespace_name` rather than a local regex. Stricter GitHub authorization and path-component grammars remain separate. See ADR 0201, ADR 0208 and ADR 0400. |
| Python control-plane lowercase-hex lexical forms | `src/gpu_control/hex.py` | Python core and Gateway runtime validators, Pydantic schema patterns, compound identifiers | Static package test rejects duplicate `[0-9a-f]` syntax in either runtime package. Public source SHA normalization remains case-insensitive by contract; separately packaged workload code owns its local boundary. |
| Gateway Ed25519 signing-key label syntax | `gateway/gpu_gateway/signing_key_identity.py` | Provider-evidence key IDs, candidate-receipt key ID suffixes, and Settings trust-key maps | The 1–64 character ASCII label grammar has one owner; receipt scope prefixes remain receipt-owned. Authorization issuer IDs and HMAC delegation IDs keep their separate domain contracts. See ADR 0401. |
| Sites Worker lowercase-hex lexical forms | `sites/gpu-control-sites/worker/hex.js` | OAuth state, provider run IDs/fingerprints, training digests, compound checkpoint/request identifiers | Worker architecture check rejects both common character-class spellings outside the codec; domain modules compose fixed-width fragments for compound identifiers. |
| Owner-training adapter readiness shape | `sites/gpu-control-sites/contracts/owner-training-readiness.json` | Generated Sites Worker and Modal fields; Worker validates the adapter projection before combining it with owner and budget policy | Exact fields, blocker vocabulary, fingerprint form, and ready/blocker consistency are enforced; unknown adapter fields fail closed. Owner identity, GitHub access, budget, and workload admission remain Sites-owned. See ADR 0418. |
| Modal provider-adapter capability projection | `sites/gpu-control-sites/contracts/provider-adapter-capabilities.json` plus the shared provider and workload registries | Modal emits the catalog-derived provider/workload projection; Sites validates exact shape, order, and paid-fallback metadata | Unknown fields or registry drift make adapter routes unavailable. Gateway readiness remains independently owned. See ADR 0419. |
| Python Gateway experiment run states | `gateway/gpu_gateway/run_state.py` | `ExperimentService`, experiment MCP facade/input schema, run-slot release, artifact pruning, delegated approval, provider-active query subset, provider-account lease completion, backup quiescence | One typed vocabulary and terminal-state membership for Gateway-owned run rows. Backup SQL renders from the owner; the static database function is contract-checked. Provider observations and Sites/Modal provider lifecycle contracts remain separate. See ADR 0209, ADR 0211 and ADR 0213. |
| Python Gateway run cleanup state | `gateway/gpu_gateway/run_state.py` | Gateway result schema and run/lease/recovery lifecycle consumers | One typed vocabulary for Gateway-owned `unknown`/`pending`/`complete`/`not_required` cleanup state. Provider-facing cleanup claims remain in their separate lifecycle contract; immutable SQL migration history is not rewritten. See ADR 0357. |
| Gateway experiment input field constraints | `gateway/gpu_gateway/experiment_input_fields.py` | Service-level `Prepare`, ChatGPT-facing `PrepareInput`/`ListInput`, `Workload`, and persisted `PlanV2` schemas | Shared max-cost syntax, idempotency-key bounds, workload-key length limits, and short-run input/configuration bounds. Defaults and distinct model responsibilities remain caller-owned; `PlanV2.runtime_seconds` keeps its separate 24-hour limit. See ADR 0210, ADR 0212 and ADR 0214. |
| Gateway public run view and candidate-result integrity | `gateway/gpu_gateway/run_public_view.py` | `ExperimentService` after owner-scoped reads | One owner redacts internal run fields and revalidates persisted candidate GPU success evidence on every public read; owner authorization and queries stay in the service. See ADR 0420. |
| Python control-plane trimmed text | `src/gpu_control/text_contract.py` | Domain exception types, caller-owned field limits and collection constraints | `require_control_text` owns nonempty, trimmed, ASCII-control-free validation; optional length limits stay with fields that already define one. Differing accepted languages remain local. |
| Sites fixed workload identity/defaults and capability order | `sites/gpu-control-sites/workloads/registry.json` | Generated `worker/workload_registry.js`, `modal/workload_registry.py` | CI checks generated copies; update source JSON and regenerate, never hand-edit generated copies. Unique `capability_order` values are generator-validated. The legacy Gateway deploy fixture repeats selected immutable Kaggle/HF pins and has a focused contract test; its resource limits, transport, cleanup, and cost policy remain Gateway-owned. |
| MCP artifact response chunk bound | `sites/gpu-control-sites/worker/artifact_transfer_policy.js` | MCP schema, experiment/training argument validators, artifact storage | One bounded maximum is enforced across advertised schema, both validators and historical Colab artifact reads by a static architecture check. |
| GitHub App installation scope and live readable repositories | Sites D1 GitHub App tables plus server-side GitHub App configuration | GitHub installation and the linked user's current access are external authorities; the Worker computes their intersection | All-repository and selected-repository installations are supported. Connector login alone is not the Worker credential. Each source read uses a short-lived, exact-repository-scoped installation token. Read access does not itself register a source or authorize compute. |
| Registration, exact source SHA and execution spec | Sites D1 | `training_register`/`training_list` tool responses | Registration is not by itself proof of executable runtime/admission. |
| Plan, idempotency, authorization, budget reservation, owner-visible run identity and cleanup evidence | Sites D1 | MCP response and provider observations | D1 is the product ledger. For owner-selected training it records the immutable plan, one-time dispatch reservation, rejection and verified cleanup; it does not mirror every transient provider state. |
| Provider operation and recovery identity | Provider-specific coordination record bound to one D1 run/plan | RunPod `provider_account_leases` and lease events; D1 `modal_gpu_active_lease`; Modal custom-training `modal.Dict` journal | Historical Colab operation journals remain in D1 but are not written by the active Worker. Provider records fence provider-specific work and are not alternate product ledgers; missing handles remain uncertain until the same operation is reconciled. |
| Cleanup evidence | Provider-specific receipt or observation bound by its recovery owner; D1 `cleanup_state` remains the public lifecycle projection | RunPod's exact receipt variants and account-lease binding; Modal CPU's bounded-lifetime absence evidence; legacy Runner receipt read by `execution_origin.js` only to classify history; adapter cleanup observations; owner-training confirmation timestamp | The `cleanup_receipt_json` column does not define one cross-provider JSON contract. RunPod receipts can authorize lease recovery; other forms carry different evidence and use their own validators. The historical Runner shape is not used as generic cleanup proof. Do not normalize these meanings into one schema (ADR 0416). |
| Provider/Sandbox execution and resource cleanup | Provider resource inspected by its lifecycle adapter | RunPod API job; Modal GPU function or custom Sandbox; Sites D1 stores owner-visible cleanup evidence | Provider observations can be newer than the ledger or coordination record. A timeout or missing handle is `uncertain`, never proof of failure or permission to create a replacement. |
| Custom adapter dispatch claim and run journal | Modal `modal.Dict` store in the PR #70 custom-training adapter | D1 reservation; Modal Volumes hold staged source/checkpoints/artifacts | Atomic claim prevents duplicate Sandbox creation. On response loss, query the same run and recover the deterministic handle; do not submit again. This journal is specific to custom training, not a universal provider journal. |
| Artifact bytes and R2 binding operations | `worker/run_artifacts.js` owns raw Sites R2 access, required read/write capability checks, verified object IO, and D1 artifact references | Modal CPU readiness declares write; legacy Colab objects are read only through the namespace-specific history function (ADR 0149) | The architecture guard rejects raw `BUCKET` references elsewhere in the runtime. Metadata match does not prove bytes; independently retrieve and hash when acceptance requires it. |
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
| Google Colab | No active provider route; compatibility rejects new operations and historical owner-bound reads remain | Retired in the current candidate. Preserve existing schema, migrations, and history; do not revoke OAuth or delete external resources as part of source retirement. |

## Technology and contract inventory

| Surface | Language/runtime | Persistence/build/test |
| --- | --- | --- |
| Sites control plane | JavaScript ES modules, Cloudflare Worker | D1/Drizzle forward-only SQL, R2; npm; Node test runner; registry generator |
| Modal adapter and workloads | Python, Modal | Modal Dict/Volumes and provider APIs; pinned requirements; pytest; custom packaging checks |
| Generic control library | Python 3.11+ | `pyproject.toml`, `uv.lock`, pytest; package exposes `gpu-control` CLI |
| Gateway compatibility/service area | Python 3.11+, FastAPI/SQLAlchemy modules retained in source | `gateway/pyproject.toml`; `Settings.from_environment(mapping)` in `config.py` owns general service/provider parsing and validation, `Settings.from_env()` is its process-environment adapter, `_comma_separated_values()` owns shared list-value normalization, and `Settings.validate()` composes domain-specific checks in a stable order; `artifact_capacity_config.py` owns artifact root/headroom parsing, and `artifact_filesystem.py` owns shared read-only mount/free-space probes; `workload_config.py` owns the operator workload model and registry source/loader. Test-only `dedicated_filesystem_test_support.py` owns the path-scoped artifact-device simulation and probe-directory fixture used by in-process contracts and isolated worker subprocess tests (ADRs 0226–0227); `configuration_environment_test_support.py` owns the shared AST scanner and Settings environment-name inventory helper used by environment-ownership contracts; `docker_test_support.py` owns the bounded Docker daemon readiness precondition shared by opt-in integration modules (ADR 0398); `gateway_architecture_test_support.py` owns AST loading from the Gateway package for its source-boundary tests (ADR 0399). `test_configuration_ownership.py` covers Settings parsing and validation; `test_deployment_environment_ownership.py` owns deployment template inventory and secret-placeholder contracts (ADR 0238); `test_workload_registry_ownership.py` owns workload model/registry-source, registry-environment and OAuth-scope ownership contracts (ADR 0236); `test_process_environment_ownership.py` owns direct/imported environment access scans and the process-environment wrapper boundary (ADR 0237); `test_http_route_ownership.py` owns HTTP route composition boundaries (ADR 0234). `gateway/tests/ci/*.txt` owns routine CI suite membership; `opt-in.txt` records infrastructure-dependent modules and their prerequisites (ADR 0235), `test_test_module_structure.py` enforces full, disjoint test-module assignment, and `test_test_fixture_ownership.py` guards shared fixture ownership (ADR 0466). Gateway CI tests provider-runtime compatibility imports, capacity-event and provider-account lease lifecycle contracts, local owner-auth bootstrap/login/session abuse limits, OAuth lifecycle/PKCE/registration/grant rotation, local-admission policy/plan/worker/result contracts and worker recovery/fencing/cleanup, artifact-storage and in-process experiment API contracts, PostgreSQL runtime-role ACL/Store/read-only contracts, and PostgreSQL-backed migration/concurrency/OAuth suites. It does not deploy the legacy FastAPI service. |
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
2. **Python/JavaScript contract coverage is intentionally partial:**
   `src/gpu_control` models policy, execution plans and provider lifecycle;
   Sites Worker implements the live user-facing contract independently in
   JavaScript. Generated subcontracts now cover common provider/workload
   catalogs, version-2 adapter-plan fields, shared run/cleanup vocabularies,
   adapter error/status pairs and selected artifact references. There is not
   one complete cross-runtime schema for all plan, observation, cleanup receipt
   and capability semantics; those remain explicit A10 follow-up areas.
3. **Run state across D1 and provider-specific journals:** [ADR 0002](decisions/0002-run-state-authority.md)
   now inventories the RunPod lease/event tables, Colab operation journal,
   Modal GPU active lease and Modal custom-training Dict journal. D1 remains
   the owner-visible product ledger; provider inspection remains execution
   evidence. These different coordination records are not duplicates, but
   route-by-route response-loss, terminal-state, cleanup, retention and
   journal-loss behavior still needs conformance review.
4. **Provider implementation wrappers:** `gateway/gpu_gateway` has modules
   such as Kaggle/HF backends that delegate to `modal/provider_runtime`; tests
   and Docker packaging enforce those compatibility imports. Preserve only
   wrappers with verified callers/contracts.
5. **Sites size and cohesion hotspots (line counts measured at source commit
   `8f1f79f6a2197033c7531365f323e7fc306c7755`, 2026-12-06):** Sites
   `worker/index.js` (143) is the HTTP
   composition root; `mcp_tool_dispatch.js` (29) routes tools, and the extracted
   `experiment_prepare_dispatch.js` (48) composes prepare dispatch.
   Contract-heavy Worker modules include `mcp_tool_contract.js` (258),
   `delegated_experiment_prepare.js` (66),
   `delegated_experiment_submission.js` (206), `runpod_submission.js` (232),
   and `runpod_lifecycle.js` (154). The latter two divide approved submission
   from existing-run reconciliation rather than splitting internal helpers.
   GitHub App lifecycle orchestration is concentrated in
   `github_app_connection.js` (121), `github_app_repository_access.js` (161),
   `github_app_configuration.js` (46), and
   `github_app_installation_store.js` (139) own connection, source
   authorization, readiness composition, and installation reads as separate
   contracts. The store owns OAuth completion persistence, conflict
   classification, and disconnect cleanup; the configuration module owns the
   shared setup-guide URL and repository permission policy; the connection
   module owns remote verification and token sealing. The
   connection lifecycle is separate from linked-user source authorization;
   continue evaluating their interfaces without moving token policy into MCP
   orchestration. `github_repository_identity.js` (33) owns GitHub
   owner/name syntax and remains a small leaf module.
   The Modal GPU admission and budget owners are `modal_gpu_policy.js` (41)
   and `provider_budget_policy.js` (196). Training-plan state, provider
   observations, and lifecycle reconciliation have separate owners in
   `training_plan_state.js` (105),
   `training_provider_observations.js` (175), and
   `training_tool_reconciliation.js` (131); `training_tools.js` (82) routes to
   them. `experiment_tool_dispatch.js` composes the RunPod submission and
   lifecycle owners described above. These sizes identify where to inspect responsibilities, not a mandate
   to split files.
   `google_colab_lifecycle.js` is absent after Colab retirement; retired history
   readers remain separate. Worker integration suites stay organized by use
   case: owner-selected source, plan authorization, experiment prepare,
   delegated existing-run operations (`delegated_experiment_operations.integration.test.js`),
   reconciliation (`delegated_experiment_reconciliation.integration.test.js`),
   and the delegated prepare/submit retry journey
   (`delegated_experiment_submission.integration.test.js`), result/artifact
   retrieval (`delegated_result_artifacts.integration.test.js`), training
   tools, execution tools, owner connections, capabilities/public status, and
   registration. Test ownership follows the operation owners and use cases;
   the module-size measurements above are navigation evidence, not extraction
   thresholds.

   **Python line counts measured at A699 source commit `ed21147758cd7a3564143ea613a075b56431d034`,
   2026-12-06:** substantial
   modules include Gateway `service.py` (346), `admission.py` (193),
   `experiment_capabilities.py` (233), `experiment_prepare.py` (76),
   `experiment_gpu_prepare.py` (87), `experiment_local_cpu_prepare.py` (74),
   `experiment_submission.py` (102),
   `experiment_plan_admission.py` (119),
   `provider_account_lease_store.py` (691), `experiment_api.py` (54),
   `experiment_list.py` (95), and
   `experiment_run_api.py` (73), `experiment_artifact_api.py` (51),
   `experiment_api_contracts.py` (99),
   `config.py` (424), `worker.py` (298), and `store.py` (193); artifact
   capacity parsing and read-only filesystem measurements now have focused
   owners in `artifact_capacity_config.py` (29) and `artifact_filesystem.py`
   (25). Reusable core
   `execution.py` (485) and `results.py` (475); and Sites-owned Modal
   `modal/provider_adapter_core.py` (311),
   `modal/provider_adapter_contract.py` (237),
   `modal/provider_adapter_submission.py` (254),
   `modal/provider_adapter_runpod.py` (129),
   `modal/custom_training_backend.py` (377),
   `modal/custom_training_output_contract.py` (74), and `modal/provider_adapter.py`
   (343). Kaggle submission and lifecycle remain in
   `modal/provider_runtime/kaggle_backend.py` (315). Manifest validation and
   verified private Kernel staging live in
   `modal/provider_runtime/kaggle_kernel_staging.py` (103; ADR 0442). Exact
   staged source and security-sensitive metadata proof for ambiguous
   submissions live in
   `modal/provider_runtime/kaggle_source_reconciliation.py` (73; ADR 0441);
   output capture, result validation, and optional artifact publication live in
   `modal/provider_runtime/kaggle_result_capture.py` (118; ADR 0439).
   Investigate cohesive responsibilities and
   caller-facing interface cost before splitting these modules.

   Gateway configuration ownership is covered by
   `test_configuration_ownership.py`,
   `test_deployment_environment_ownership.py`,
   `test_workload_registry_ownership.py`, and
   `test_process_environment_ownership.py`, with shared AST inventory in
   `configuration_environment_test_support.py`. Experiment API contracts are
   split by admission, architecture, artifact readiness, capabilities,
   lifecycle, owner reads, provider cleanup, and RunPod authorization, with
   shared setup in `experiment_api_test_support.py`. The former combined
   `test_service.py` is split between direct service contracts and
   `test_service_worker_lifecycle.py`, with stable setup in
   `service_test_support.py` (ADR 0421). PostgreSQL/database
   runtime contracts are split across coordination, migrations, OAuth and
   rotation, backup integrity, runtime roles, Store paths, and read-only
   behavior. The `gateway/tests/ci/*.txt` manifests own suite membership and
`test_test_module_structure.py` enforces collection and manifest assignments;
`test_test_fixture_ownership.py` guards reusable fixture boundaries. These are
   navigation/ownership links; test-file line counts are omitted because they
   change frequently without changing test ownership.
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
- Gateway test modules must define each top-level `test_*` function once;
  `gateway/tests/test_test_module_structure.py` catches silent Python name
  shadowing before it hides a test from collection. The separate
  `gateway/tests/test_test_fixture_ownership.py` guard prevents dedicated
  artifact-filesystem fixture logic from being copied across test modules.
- RunPod source-contract checks and reusable test-fixture ownership checks live
  in `tests/test_runpod_architecture.py` and
  `tests/test_runpod_fixture_ownership_architecture.py`, respectively.
- Sites artifact metadata comes from `.openai/hosting.json`; artifact checks
  compare the packaged manifest byte-for-byte instead of repeating its values.

## Reproduction commands for structural inventory

```sh
git status --short --branch
git show -s --format='%H %cs %s' HEAD
cd sites/gpu-control-sites && node scripts/check-worker-architecture.mjs && cd ../..
uv run --extra dev pytest -q tests/test_import_graph_boundaries.py \
  tests/test_gateway_worker_architecture.py \
  tests/test_gateway_contract_ownership_architecture.py \
  tests/test_gateway_private_api_architecture.py \
  tests/test_runpod_architecture.py \
  tests/test_runpod_fixture_ownership_architecture.py \
  tests/test_architecture_map_graph_counts.py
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
  gateway/gpu_gateway/store.py gateway/gpu_gateway/worker.py \
  sites/gpu-control-sites/modal/provider_adapter.py \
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
