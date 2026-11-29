# Repository architecture map

**Snapshot:** 2026-11-30 (Asia/Tokyo)
**Source and release checkpoint:** changing head, CI, review, deployment, and
provider acceptance are maintained in [Project status](../STATUS.md), which
is authoritative for release state. This map describes module ownership and
architecture, not release readiness.

The latest measured structural and test observations are dated entries in
[`refactoring-progress.md`](refactoring-progress.md). They describe only the
specific commit and validation listed there; do not infer current hosted
behavior from them.
The reusable Python core now has a package-boundary check for cycles among
explicit runtime imports of implementation modules. The check omits
`__init__.py` API aggregators and `TYPE_CHECKING` imports, and does not cover
Gateway or dynamic imports; see [ADR 0026](decisions/0026-python-provider-contract-error-owner.md).
**Measured at source commit `bf06be0` (2026-11-29):** the reusable Python
implementation graph contains 39 modules and 136 explicit runtime import
edges, with no cycles under the guard's stated scope. The Gateway implementation
graph has 39 modules and 100 explicit runtime edges; A74 removed the
adapter/registry cycle, while one OAuth/store strongly connected component
remains for A75. `ProviderContractError` is owned by
`gpu_control.providers.base`; the controller import remains a same-object
compatibility path. These measurements omit package initializers and
`TYPE_CHECKING` imports; dynamic import behavior is outside the check.
**Measured at A75 source commit `70ff689` (2026-11-29):** the Gateway graph now
contains 41 implementation modules and 105 explicit runtime imports, with no
cycles under the same guard. `errors.py` owns the shared Gateway exception;
`oauth_schema.py` owns OAuth table definitions independently from run-state
metadata. `service.GatewayError` and `local_oauth` table names remain
same-object compatibility imports.
**Measured at source commit `2b31faf` (2026-11-29):** the reusable Python core
contains 40 implementation modules and 140 explicit runtime import edges, with
no cycles under the guard. `providers/runpod_time.py` owns UTC parsing,
validation, and `Z` formatting for RunPod pricing, occupancy, and reconciliation
evidence; an AST check prevents duplicate timestamp codecs in RunPod modules.
**Measured at source commit `b9d2a91` (2026-11-29):** the reusable Python core
contains 41 implementation modules and 144 explicit runtime import edges, with
no cycles under the same guard. `gpu_control.json_object` owns duplicate-key
rejection and optional size-bounded object decoding for persisted execution,
lifecycle, result, and provider-capture contracts.
**Measured at source commit `bf88e5d` (2026-11-29):** the reusable Python core
contains 42 implementation modules and 154 explicit runtime import edges, with
no cycles under the same guard. `gpu_control.utc_timestamp` owns direct ISO
parsing, UTC-offset validation and canonical `Z` formatting across the core and
Gateway runtime; its generic ISO parser preserves offset semantics for Docker
epoch conversion. Domain callers retain their error and whitespace contracts.
**Measured at A80 source commit (2026-11-29):** the core remains acyclic at 42
modules/156 edges. `gpu_control.json_object` also owns bounded UTF-8/JSON object
decoding for authenticated RunPod log results and Orbitune acceptance bytes;
domain bounds, authentication, schemas, and public errors remain local.
**Measured at A81 source commit `1f9c923` (2026-11-29):** the reusable Python
core remains acyclic at 42 modules/158 explicit runtime edges. The shared
`gpu_control.json_object` decoder also handles RunPod REST v1/v2 bounded
responses while retaining each API version's distinct top-level shape and
error policy.
**Measured at source commit `56bdbc6` (2026-11-29):** the Sites Worker graph
is acyclic across 90 runtime modules. `worker/index.js` is 143 lines and
`worker/mcp_tool_dispatch.js` is 113 lines. The former 1,873-line
`worker/index.test.js` integration suite is split by contract into
`worker/index_auth_capabilities.integration.test.js` (292 lines),
`worker/modal_gpu_policy.integration.test.js` (252 lines),
`worker/modal_cpu_lifecycle.integration.test.js` (458 lines),
`worker/experiment_tools.integration.test.js` (357 lines), and
`worker/delegated_experiment_lifecycle.integration.test.js` (466 lines).
Their 107-line shared environment and plan fixture is
`test-support/worker_integration_fixtures.js`, outside the Worker runtime.
Owner-selected training registration remains isolated in
`worker/training_registration.integration.test.js` (639 lines), with its
27-line registration-specific fixture outside the runtime. This map measures
source structure only; it does not establish release or hosted-client behavior.

The A44 architecture guard and package builder share one check requiring every
runtime module to be reachable from `worker/index.js`; the current 91-module
inventory contains no orphaned modules. A synthetic graph fixture protects
this packaging contract.
At A83, `worker/json_codec.js` owns fatal UTF-8 decoding and JSON syntax
parsing for both bounded HTTP request and response readers. Their stream
limits, cancellation behavior, shape rules, and public error mapping remain at
the respective boundaries; JavaScript duplicate-key rejection is not claimed.
The reachable Worker graph contains 91 runtime modules at the A83 source head.
The same architecture guard checks ownership of protected environment
bindings across dot, optional-chain, bracket and direct-destructuring syntax;
the check is intentionally lightweight and does not prove alias data flow. See
[ADR 0024](decisions/0024-configuration-boundary-guard-syntax.md).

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
  M --> C[Google hosted Colab API MCP]
  C --> CR[Run-owned Colab runtime]
  CR --> D
  CR --> O[Owner-scoped R2 artifacts]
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

This diagram combines the previously accepted fixed-workload routes and the
owner-selected Modal and Colab source implementations merged via PR #70. Do
not infer these source paths are deployed. The intended agent workflow
discovers authorized sources and compatible external routes from current
capabilities, keeps
provider IDs internal, and returns verified results and cleanup. Colab now
uses the shared MCP dispatcher and D1/R2 lifecycle in source. Direct external
Colab MCP or CLI calls still bypass the Sites owner, run-history and cleanup
ledger, and are outside GPU Control acceptance.

The Colab owner-connection setup/callback handlers are composed through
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

A static import graph is the single runtime module inventory: the architecture
check enforces acyclic imports and the build copies the reachable closure from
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
flat-scalar and size constraints. Their signature formats and errors remain
in the Gateway authorization boundary. The Sites Worker and Modal adapter keep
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
| Fixed workload definitions | IDs, provider route, declared fixed resource/workload metadata | `sites/gpu-control-sites/workloads/registry.json` | Generated into Worker JS and Modal Python; generator validates provider route compatibility. |
| Provider and route identity | Provider billing class, credit eligibility, canonical route IDs, GPU/adapter-host flags and fixed route metadata | `sites/gpu-control-sites/workloads/provider-catalog.json` | Generated into `worker/provider_catalog.js`; MCP filters, capability projection, budget route mapping and adapter-route selection consume this copy. D1/provider evidence still owns current readiness, limits and execution state. |
| Sites owner identity syntax | Accepted syntax for the authenticated MCP subject used as the durable Sites owner key | `worker/owner_identity.js` | GitHub, Colab, RunPod adapter and training authorization flows consume `isValidOwnerId`; the architecture guard prevents local copies of the rule. This validates syntax only and does not authenticate the caller. |
| Google Colab connection configuration | OAuth client/callback validity and 256-bit token-encryption readiness | `worker/google_colab_connection.js` | This module owns the raw OAuth and encryption bindings and exports `googleColabConnectionConfigured`; setup and callback routes consume that checked predicate. The architecture guard forbids direct key reads elsewhere. See [ADR 0022](decisions/0022-colab-token-encryption-configuration-owner.md). |
| Owner-selected source identity | GitHub App installation proof, immutable GitHub user subject linked to one Sites owner, selected-repository-scoped installation tokens | `worker/github_app_connection.js`, `worker/github_tools.js`, `worker/training_source.js`, `drizzle/0035_github_owner_identity.sql` | `github_app_connection.js` verifies `/user` and exact installation access in the GitHub setup OAuth flow, owns all raw GitHub App bindings, and provides only a checked client-ID/callback or public slug projection to other modules; the projection excludes app/client secrets, private keys, and token-encryption keys. It stores only the numeric GitHub subject in `github_owner_identities` and rejects cross-owner reuse or silent identity switches. `github_tools.js` owns Sites tool orchestration; `training_source.js` owns source registration and immutable commit resolution. User OAuth tokens are discarded; installation tokens are exact-repository read-only and trusted control-plane/stager input, never workload input. The immutable subject is also the external MCP login link. |
| External MCP client authentication | DCR, consent, GitHub owner proof, PKCE, short-lived access/rotating refresh tokens, audience and scope checks | `worker/mcp_oauth.js`, `worker/mcp_oauth_routes.js`, `worker/github_oauth_routes.js`, `worker/mcp_request_auth.js`, `worker/index.js`, `worker/github_app_connection.js`, `drizzle/0036_mcp_oauth_clients.sql` | `mcp_oauth.js` owns OAuth state/token protocol; `mcp_oauth_routes.js` owns discovery, registration, consent, token and revocation HTTP contracts; `github_oauth_routes.js` owns GitHub setup/callback and selects the corresponding owner-proof flow from persisted state; `mcp_request_auth.js` resolves ChatGPT/OAuth request identity and produces bearer challenges; `index.js` composes route dispatch and passes a resolved owner principal to existing tools. Clients share the same D1 plans, provider policies, run ledger and artifacts; OAuth execute scope does not bypass plan authorization or provider admission. Source is not deployed until migration and external-client handshake are verified. |
| Custom workload contract and inspection use case | Allowed task, entrypoint, Python version, GPU profiles, output paths, pinned lock and safe user-facing inspection response | `worker/training_contract.js`, `worker/training_inspection.js` | `readTrainingSourceContract` owns provider-neutral immutable manifest/lock verification; `readPublicTrainingContract` composes Modal readiness for compatibility. `.gpu-control/experiment.json` is required at the immutable commit; no repository Dockerfile or arbitrary shell command. |
| Training policy, runtime profile, and authorization identity | Authoritative lane ceilings/defaults, normalized owner-selected runtime environment, and shared training control-plane identity | `worker/training_policy.js`, `worker/training_runtime_profile.js`, `worker/map_training_configuration.js`, `worker/training_security_configuration.js` | Input/MCP contracts consume policy constants; MAP runtime bindings are normalized by `map_training_configuration.js`; owner runtime bindings are normalized by `training_runtime_profile.js`; the shared control-plane SHA is read only by `training_security_configuration.js`. The architecture check enforces these raw-binding boundaries. These leaf modules do not depend on plan orchestration. |
| Modal CPU workload policy | Fixed CPU resource limits, cost estimate, pricing provenance, and pinned source/image identity | `worker/modal_cpu_policy.js`, `worker/modal_cpu_configuration.js` | Resource and cost policy has one owner; `modal_cpu_configuration.js` validates and normalizes repository, source SHA, image digest, and image fingerprint for planning, health, capability, submit, and result verification. The profile does not configure provider account limits or enable GPU execution. |
| RunPod execution and cost-estimate policy | Fixed canary runtime, request timeout, job TTL, endpoint idle validation and estimate basis | `worker/runpod_execution_policy.js`, `worker/runpod_plan.js`, `worker/runpod_provider.js` | One immutable policy feeds plan validation/pricing and the provider request. The estimate includes documented default initialization, request TTL and verified idle timeout but explicitly is not a RunPod billing cap; retries and endpoint overrides can increase actual charges. The `$1.00` ceiling is a Sites reservation only. |
| Provider adapter transport and credentials | Validated endpoint, HMAC signing, proxy authentication and adapter configuration status | `worker/provider_adapter_client.js` | This module is the sole interpreter of `PROVIDER_ADAPTER_*` bindings. It exposes a safe `not_configured` / `configured` / `invalid` projection; RunPod maps that status to its existing public error contract. |
| RunPod selected transport and provider profile | Explicit direct-versus-relay selection plus immutable endpoint, GPU, price, pool and source identity | `worker/runpod_configuration.js` | `inspectRunpodConfiguration` is the sole interpreter of `RUNPOD_USE_PROVIDER_ADAPTER` and the RunPod profile. Capability readiness and `RunpodV2Client` consume the same parsed outcome; an explicitly selected but unavailable relay fails closed even if a direct API key is also present. The existing `readRunpodConfiguration` remains a profile-only projection for plan/lifecycle callers. See [ADR 0023](decisions/0023-runpod-transport-configuration-authority.md). |
| Plan, admission and accounting | Source preview, prepared-plan persistence, exact submit, budget reservation, authorization, lifecycle | `worker/training_preview.js`, `worker/training_prepare.js`, `worker/training_submit.js`, `worker/google_colab_plan.js`, `worker/google_colab_lifecycle.js`, `worker/training_plan_state.js`, `worker/training_authorization.js`, `worker/modal_cpu_submission.js`, `worker/provider_budget_policy.js`, `worker/modal_account_evidence.js`, `drizzle/*.sql` | `training_preview.js` and `training_prepare.js` own the Modal MAP/custom-training plans; `google_colab_plan.js` prepares a separate owner-selected public-source Colab plan for the shared `experiment_*` interface. `training_submit.js` and `google_colab_lifecycle.js` enforce their provider-specific submit/recovery contracts. `provider_budget_policy.js` owns D1-backed provider budget projection and atomic reservations. D1 owns Sites-side authorization/reservations; `modal_account_evidence.js` validates short-lived operator-observed Modal account evidence separately from that ledger. Colab stores an exact-submit positive-CU attestation in the shared authorization row; the new column defaults false for historical records. `gateway_delegated_plans` is a historical table name for Sites adapter runs. Admission remains off under parked policy. |
| Sites transport and MCP dispatch | Validate request, authenticate, route to domain/provider modules | `worker/index.js`, `worker/http_request_body.js`, `worker/http_response_body.js`, `worker/training_authorization_routes.js`, `worker/mcp_protocol.js`, `worker/mcp_tool_dispatch.js`, `worker/mcp_tool_errors.js`, `worker/mcp_tool_result.js`, `worker/experiment_list.js`, `worker/experiment_status.js`, `worker/execution_origin.js`, `worker/provider_adapter_run_store.js`, `worker/local_run_cancellation.js`, `worker/run_reconciliation.js`, `worker/modal_cpu_submission.js`, `worker/modal_cpu_lifecycle.js`, `worker/delegated_experiment_lifecycle.js`, `worker/modal_http_client.js`, `worker/provider_adapter_client.js`, provider lifecycle modules | `index.js` owns HTTP route composition and wires protocol, identity, result, authentication, and provider-specific route modules; `http_request_body.js` owns bounded request-body reading and format-neutral form/JSON decoding; `http_response_body.js` owns bounded external response byte collection, cancellation, and strict UTF-8/JSON-object decoding for Modal, RunPod, and authenticated adapter clients while callers retain provider-specific status and public error semantics (ADR 0032); `training_authorization_routes.js` owns the legacy MAP/fixed-CPU Sites browser confirmation and exact one-use challenge lifecycle; owner-selected plans use MCP submit authorization; `mcp_protocol.js` owns supported versions, request metadata/name checks, and read/execute scope selection; `mcp_tool_dispatch.js` owns authenticated tool-to-domain/provider routing; `mcp_tool_errors.js` owns the bounded stable public MCP error-code mapping; `mcp_tool_result.js` owns the canonical result envelope and versioned text/structured response projection; `experiment_list.js` owns the owner-scoped merged local/delegated run-list read model; `experiment_status.js` owns the local ledger status/result projection; `modal_cpu_submission.js` owns the owner-bound Modal CPU submit use case; `modal_cpu_lifecycle.js` owns Modal CPU status synchronization, recovery, cancellation finalization, result verification and artifact persistence; `delegated_experiment_lifecycle.js` owns adapter-backed plan preparation, exact authorization, provider budget/lease claims, submit recovery, and existing-run status/cancel/artifact routing; `execution_origin.js` owns shared run-bound execution provenance validation; `provider_adapter_run_store.js` owns bounded provider-observation persistence and private-handle redaction; `local_run_cancellation.js` owns local queued/running cancellation transitions and RunPod adapter dispatch; `run_reconciliation.js` owns recovery selection/aggregation across existing delegated and RunPod runs. `modal_http_client.js` owns the fixed-origin bounded HTTP contract for Modal CPU lifecycle operations; `provider_adapter_client.js` owns signed Sites-to-Modal-adapter delegation. Persisted D1 table names and `GATEWAY_DELEGATION_*` diagnostics are retained compatibility identifiers. `index.js` remains the HTTP/auth composition root, not an experiment/provider dispatcher.
| Modal provider adapter | Verify signed Sites envelope; dispatch bounded provider/runtime operations | `modal/provider_adapter.py`, `modal/provider_adapter_core.py` | Separate Modal service and secret boundary. Adapter has provider-specific code and owner-training orchestration. |
| Custom GPU staging/execution | Fetch pinned source, resolve hash-locked wheels for manifest Python, execute manifest entrypoint under CPU/memory hard limits, collect bounded outputs and cleanup | `modal/custom_training_*.py`, `modal/custom_sandbox_entrypoint.py` | Implemented in PR #70 source; admission and release acceptance are separate. Source fetch and job execution are separate sandboxes. |
| Provider runtime shared with Gateway tests | Shared Kaggle/HF contracts, backends, artifacts, settings and canonical Orbitune payloads | `sites/gpu-control-sites/modal/provider_runtime/` | Packaged into the adapter and Gateway worker image, imported/wrapped by Gateway code. Gateway no longer carries a second Orbitune payload copy. Verify every compatibility wrapper's real caller before retirement. |
| Generic Python control library | Offline policy, source/container verification, execution plans, provider lifecycle and RunPod client | `src/gpu_control/` | Root package; Gateway depends on it. Sites Worker does not import it. AST contracts keep `gpu_control` independent of `gpu_gateway` and the Sites provider runtime, give Python core/Gateway UTC syntax one owner in `utc_timestamp.py`, and give persisted plus authenticated byte-result JSON object decoding one owner in `json_object.py`. Domain boundaries retain their existing error, size, and whitespace policy. This package is not automatically the live Sites policy engine. |
| Legacy Gateway service | OAuth, FastAPI, PostgreSQL store, queue worker, recovery supervisor and API | `gateway/gpu_gateway/`, `gateway/deploy/` | Not the current production path; `gateway/app.py` identifies local compatibility use. `errors.py` owns app errors, `oauth_schema.py` owns OAuth tables, and `tests/test_package_boundaries.py` guards the acyclic implementation graph. Do not deploy its templates for Sites. |
| GitHub Project Checks | Owner-selected, immutable-source CPU checks in a trusted container; separate from GPU experiment routing | `project_control/`, `.github/workflows/project-checks-ci.yml` | Active Project Checks workflow; no imports from the retired Gateway comment bridge. Results are public repository comments and do not change GPU provider admission. |
| Workload examples | Fixed and research workloads, Dockerfiles, data contracts | `workloads/`, `sites/gpu-control-sites/modal/provider_runtime/workloads/` | Source payloads and workload instructions are untrusted data, not control-plane policy. |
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
  able to run an owner-selected repository. Source contains Modal and hosted
  Colab owner-selected lanes; existing RunPod, Kaggle and Hugging Face
  fixed workloads do not imply arbitrary-source support. See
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
| MCP artifact response chunk bound | `sites/gpu-control-sites/worker/artifact_transfer_policy.js` | MCP schema, experiment/training argument validators, artifact storage | One 24 KiB maximum is enforced across advertised schema, both validators and Colab artifact reads by a static architecture check. |
| Selected GitHub installation/repositories | Sites D1 GitHub App tables plus server-side GitHub App configuration | GitHub installation is external authority for repository access | Connector login alone is not the Worker credential. Installation token is short-lived and repo-scoped. |
| Registration, exact source SHA and execution spec | Sites D1 | `training_register`/`training_list` tool responses | Registration is not by itself proof of executable runtime/admission. |
| Plan, idempotency, authorization, budget reservation, owner-visible run identity and cleanup evidence | Sites D1 | MCP response and provider observations | D1 is the product ledger. For owner-selected training it records the immutable plan, one-time dispatch reservation, rejection and verified cleanup; it does not mirror every transient provider state. |
| Provider operation and recovery identity | Provider-specific coordination record bound to one D1 run/plan | RunPod `provider_account_leases` and lease events; Colab `google_colab_run_operations`; D1 `modal_gpu_active_lease`; Modal custom-training `modal.Dict` journal | These records fence provider-specific work and are not alternate product ledgers. Their identities/state machines intentionally differ; response loss or missing records remain uncertain until the same operation is reconciled. |
| Provider/Sandbox execution and resource cleanup | Provider resource inspected by its lifecycle adapter | RunPod API job; Colab runtime/session; Modal GPU function or custom Sandbox; Sites D1 stores owner-visible cleanup evidence | Provider observations can be newer than the ledger or coordination record. A timeout or missing handle is `uncertain`, never proof of failure or permission to create a replacement. |
| Custom adapter dispatch claim and run journal | Modal `modal.Dict` store in the PR #70 custom-training adapter | D1 reservation; Modal Volumes hold staged source/checkpoints/artifacts | Atomic claim prevents duplicate Sandbox creation. On response loss, query the same run and recover the deterministic handle; do not submit again. This journal is specific to custom training, not a universal provider journal. |
| Artifact bytes and R2 binding operations | `worker/run_artifacts.js` owns raw Sites R2 access, required read/write capability checks, verified object IO, and D1 artifact references | Colab readiness declares read+write; Modal CPU readiness declares write | The architecture guard rejects raw `BUCKET` references elsewhere in the runtime. Metadata match does not prove bytes; independently retrieve and hash when acceptance requires it. |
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
| Google Colab owner-selected repository | Sites owner-scoped Google OAuth -> hosted Colab API MCP -> D1 operation journal -> private R2 verified artifacts -> run-owned runtime deletion | Implemented in source behind the shared `experiment_*` lifecycle. Admission and deployment availability are separate from source presence; current release evidence is maintained in [Project status](../STATUS.md) and the dated progress log. |
| Google Colab CLI/local MCP | Direct terminal CLI or browser-session local MCP | Optional for authenticated terminal clients and CI. These sessions are outside the GPU Control owner/run ledger and are not a second Sites provider route. |

## Technology and contract inventory

| Surface | Language/runtime | Persistence/build/test |
| --- | --- | --- |
| Sites control plane | JavaScript ES modules, Cloudflare Worker | D1/Drizzle forward-only SQL, R2; npm; Node test runner; registry generator |
| Modal adapter and workloads | Python, Modal | Modal Dict/Volumes and provider APIs; pinned requirements; pytest; custom packaging checks |
| Generic control library | Python 3.11+ | `pyproject.toml`, `uv.lock`, pytest; package exposes `gpu-control` CLI |
| Gateway compatibility/service area | Python 3.11+, FastAPI/SQLAlchemy modules retained in source | `gateway/pyproject.toml`; current Gateway CI tests only the Sites-owned provider runtime and compatibility imports, not the FastAPI/PostgreSQL service |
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
4. **Provider implementation wrappers:** `gateway/gpu_gateway` has modules
   such as Kaggle/HF backends that delegate to `modal/provider_runtime`; tests
   and Docker packaging enforce those compatibility imports. Preserve only
   wrappers with verified callers/contracts.
5. **Large files (implementation snapshot at PR #70 source checkpoint `7fd3f0d`):**
   `worker/index.js` 147 lines; `worker/training_authorization_routes.js` 210 lines;
   `worker/mcp_tool_dispatch.js` 113 lines;
   `worker/delegated_experiment_lifecycle.js` 399 lines;
   `worker/modal_cpu_lifecycle.js` 165 lines; Worker integration test
   `worker/index.test.js` 1,893 lines; owner-selected training registration
   lifecycle coverage is in `worker/training_registration.integration.test.js`
   (683 lines). Training preview, preparation and submission are split across
   `worker/training_preview.js`, `worker/training_prepare.js` and
   `worker/training_submit.js`; the old mixed `training_plan.js` module is
   removed. `worker/training_plan_state.js` (171 lines) owns
   persisted state/readiness/cancellation/cleanup projection, while
   `worker/training_authorization.js` (132 lines) owns exact confirmation and
   its URL.
   MAP-specific plan
   construction is isolated in `worker/map_training_plan.js` (122 lines), the
   atomic D1 authorization/budget/dispatch claim in
   `worker/training_dispatch_claim.js` (80 lines), and the existing Modal
   owner-selected builder in `worker/modal_owner_training_plan.js` (72 lines).
   Colab plan and lifecycle modules own the hosted-MCP provider path;
   `google_colab_lifecycle.js` is 372 lines. RunPod execution and estimate
   bounds are centralized in `runpod_execution_policy.js` (12 lines), which
   feeds both `runpod_plan.js` and `runpod_provider.js`. Artifact download, D1 index
   persistence and owner-scoped retrieval are in `google_colab_artifacts.js`
   (69 lines), while raw R2 access remains in `run_artifacts.js` (141 lines).
   This separates artifact transport from run-state transitions without
   introducing a second bucket-I/O boundary. MCP tool schema and GitHub source tests live
   beside their module contracts.
   `gateway/gpu_gateway/store.py` 1,156; Gateway `worker.py` 1,094;
   `modal/provider_adapter.py` 720; `src/gpu_control/execution.py` 505.
   Split by cohesive domain/use case, not line count alone.
6. **Documentation state drift:** `chatgpt-selected-repository-experiments.md`
   and `sites/README.md` have previously described source inspection as the end
   of the owner-selected lane. PR #70 implements more, but policy disables
   admission; release/current-state documents must distinguish source from
   deployed. `training_prepare` performs manifest, dependency-lock, provider,
   runtime, quote and budget checks for a run request. `training_inspect` and
   `training_preview` remain optional detailed/plan-only diagnostics.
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
- Sites artifact metadata comes from `.openai/hosting.json`; artifact checks
  compare the packaged manifest byte-for-byte instead of repeating its values.

## Reproduction commands for structural inventory

```sh
git status --short --branch
git show -s --format='%H %cs %s' HEAD
wc -l sites/gpu-control-sites/worker/index.js \
  sites/gpu-control-sites/worker/index.test.js \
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
  sites/gpu-control-sites/worker/training_prepare.js sites/gpu-control-sites/worker/training_submit.js
rg --files src/gpu_control gateway/gpu_gateway sites/gpu-control-sites/worker \
  sites/gpu-control-sites/modal
```
