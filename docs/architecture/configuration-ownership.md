# Runtime configuration ownership

**Status:** incremental inventory; Sites Worker bindings, every statically
named Modal Python environment read, and legacy Gateway parser ownership have
executable guards. Modal's computed adapter projections and Kaggle child-process
allowlist are source-owned and covered by exact-set tests. Deployment-resource
ownership and hosted configuration remain separate inventory work.

## Scope and evidence

`sites/gpu-control-sites/contracts/worker-environment-ownership.json` owns
the complete setting-to-module map for statically named Sites Worker settings.
`sites/gpu-control-sites/scripts/check-worker-architecture.mjs` loads that
contract, scans reachable Worker modules for dot access, optional chaining,
literal bracket access, and direct destructuring. A newly introduced setting
must be assigned an owner, and existing settings cannot be read outside that
owner. Two account-evidence setting names are deliberately accessed through a
computed key so one parser can serve the T4 and MAP L4 lanes; their frozen
allowlist is exported by `modal_account_evidence.js`, which is the only module
allowed to read computed Worker environment keys. The guard is included in
`npm test`.

This inventory records names and ownership only. It never records values,
credentials, account evidence, or generated secret material. Missing optional
provider settings make their route unavailable; admission gates require the
literal string `true` and therefore fail closed when absent or malformed.
The Modal-specific `contracts/modal-environment-ownership.json` contract is the
authority for every statically named runtime environment read and
whole-process-environment handoff: deployment profiles, credentials,
run-scoped staging/sandbox inputs, and provider-workload inputs. It records
exact relative module paths and permits the Kaggle token's two documented
readers: adapter route-availability construction and the separate isolated
subprocess projection. The ownership test rejects unlisted names, duplicate
or misplaced readers, and missing owners; the adapter packaging test
continues to reject protected configuration reads outside their domain owner.
The scanner recognizes literal `get`, `pop`, and `setdefault` calls on
`os.environ` aliases, literal environment subscripts, membership checks,
`os.getenv(...)`, `from os import getenv/environ`, aliases of `os` or
`os.environ`, and literal key sets that filter `os.environ.items()` into a
child-process dictionary. It does not claim data-flow coverage for dynamically
computed keys or arbitrary copies of the environment.
`modal/test_configuration_support.py` owns this AST scanning behavior. It
resolves environment and `getenv` aliases once, then reports both named reads
and whole-environment handoffs from the same parsed module. Both ownership and
adapter-packaging tests load the owner maps from the JSON contract; neither
test module maintains a second registry.
The MAP profile and security settings belong to
`modal/map_training_configuration.py`; owner-selected profile settings belong
to `modal/custom_training_plan.py`. `MAP_IMAGE_SOURCE_SHA` remains a distinct
build-time image identity: `workloads/map-training/Dockerfile` embeds it from
the immutable build argument, and `modal/map_training_configuration.py` owns
its canonical parsing before `modal/map_training_app.py` compares it with the
authorized plan source. It is not a deployment-time setting.
The MAP Modal app, training/checkpoint functions, provider resource ID, corpus
volume, and checkpoint volume names are defined once in
`contracts/map-training-identity.json` and generated for Worker and Modal.
`modal/map_training_configuration.py` imports the generated Modal constants;
the app declaration and backend lookups consume them rather than repeating
external resource identities. ADR 0169 records this cross-runtime contract.
The fixed RunPod Serverless endpoint ID is owned by
`workloads/provider-catalog.json` and generated for Worker and Modal. The
Sites runtime does not accept an independently configured endpoint ID;
`policies/repository-state.yaml` retains the distinct approved-resource record,
and `tests/test_repository_state.py` checks that record against the catalog.
The provider catalog also owns Sites monetary policy: paid Modal/RunPod
monthly and per-run ceilings, plus zero-cost ceilings and no-paid-fallback for
Kaggle/Hugging Face included-quota routes. Generated Worker validation and MCP
descriptions consume those values; D1 remains the runtime source of configured
policy and reservations and fails closed if its provider rows differ. Migration
seeds and constraints are checked against the catalog without rewriting
applied migrations. Provider compute quota is live external state; MAP's
narrower lane ceiling and Modal account-usage evidence remain separate facts.

The environment passed to Modal's `provider_adapter_api` is composed from
`map_training_adapter_environment()` and
`owner_training_adapter_environment()`. Each profile owner defines its own
projection keys; `provider_adapter.py` no longer maintains a second combined
literal key list. The owner test checks each projection against the exact
reader inventory and confirms that the adapter function uses both owners.
Modal Secret attachments remain a separate credential mechanism.

## Modal application and persistent-resource declarations

| Source identity or resource | Declaration / authority | Use and boundary |
| --- | --- | --- |
| `gpu-control-sites` app | `modal/app.py` (`APP_NAME`) | Fixed CPU inference endpoint and owner-run Sandbox lookup. No Modal Volume, Dict, or Secret declaration lives in this module. |
| `gpu-control-provider-adapter` app and resources | `modal_resource_identity.py` owns the provider resource ID, derived app name, three Volume names, two Dict names, and two Secret names. `custom_training_plan.py` re-exports the provider resource ID through its import for existing in-package callers. | `provider_adapter.py` declares and attaches these resources. The ownership test prevents the resource-name literals from spreading to other Modal runtime modules. Secret values are not part of this inventory. |
| MAP training app and Volumes | `contracts/map-training-identity.json`, generated for Worker and Modal | `map_training_app.py` binds `gpu-control-map-corpus` and `gpu-control-map-checkpoints` with `create_if_missing=False`; provider lookup code consumes generated identity. Resource provisioning and hosted contents are external state. |
| `gpu-control-modal-gpu-canary` app / `run_canary` | Isolated deployment declarations in `gpu_canary.py`; the fixed `provider_resource_id` is in the workload registry. | `test_modal_gpu_backend.py` asserts source equality with the control-plane route. The local app declaration is intentional: ADR 0063 keeps the canary image independent from control-plane modules. It has no attached Secret or persistent Volume. |

`test_modal_resource_ownership.py` scans Modal runtime ASTs and constrains
`modal.App`, persistent `Volume.from_name(create_if_missing=...)`, `Dict`, and
`Secret` declaration sites to these owner modules. It also requires the
owner-training Modal resource names to be defined only in
`modal_resource_identity.py`. Runtime `from_name` lookups without a creation
policy remain consumers, not declarations. This protects
source ownership only; it does not query Modal, prove resources exist, or
establish which Secret values are attached in the hosted account.

## Canonical policies and packaged resources

The normative GPU resource limits live in `policies/gpu-policy.yaml`; the
installable `gpu_control` package carries the generated resource
`src/gpu_control/default_policy.yaml`, read by `policy.load_policy()`. The
normative result and artifact limits live in `policies/result-policy.yaml`;
`src/gpu_control/default_result_policy.yaml` is their generated resource,
read by `results.load_result_policy()`. The
normative paid-execution identity/security policy lives in
`policies/paid-execution-policy.yaml`; its generated package resource is
`src/gpu_control/default_paid_execution_policy.yaml`, read by
`paid_authorization.load_paid_execution_policy()`. These policies remain
separate because they govern GPU request limits, result collection, and workflow
identity/authorization respectively. `scripts/sync_policy_resources.py` is the sole copier, and
`tests/test_policy_resource_sync.py` verifies exact byte freshness and sync
behavior; domain tests continue to compare parsed policy semantics.

`src/gpu_control/yaml_policy.py` is the one bounded YAML mapping parser for
GPU, result, and paid-execution policy files. It caps reads at 256 KiB, checks
UTF-8, and rejects duplicate or non-string keys, including duplicate keys after
YAML merge expansion. `policy.py`, `results.py`, and `paid_authorization.py`
remain the owners of their own schema and semantic checks (ADR 0329). The GPU
policy requires exact integer version `1` and integer resource limits;
`tests/test_policy.py` owns those input and effective-limit contracts (ADR
0327). The paid-plan builder and RunPod catalog selector consume the resulting
effective-policy mapping through strict type checks; they do not coerce
integers or cost ceilings at the provider boundary (ADR 0328).

## Modal provider credential boundaries

The credential inventory below records distinct consumers without recording
credential values. Secret values were not read during this source review.

| Setting or secret boundary | Read/validation owner | Consumer and boundary |
| --- | --- | --- |
| `PROVIDER_ADAPTER_KEY_ID`, `PROVIDER_ADAPTER_HMAC_KEY_B64` | `provider_adapter_auth.authenticate_delegation()` reads the adapter-auth Secret and validates the identifier, base64, and decoded key length. | `provider_adapter._verify()` delegates each signed Sites request to this module for canonical envelope/HMAC verification and atomic nonce claim. These keys authorize the Sites-to-Modal adapter envelope and are separate from provider credentials. |
| `KAGGLE_API_TOKEN` | `_service()` reads it to decide whether the Kaggle route is configured; `ProviderSettings.validate()` checks token shape. | `provider_runtime.kaggle_backend._default_runner()` intentionally reads it again at subprocess launch and passes only this token plus an explicit basic environment allowlist. The launch-time read is a credential projection boundary, not a second provider-selection policy. |
| `HF_SPACE_READ_TOKEN`, `HF_ARTIFACT_WRITE_TOKEN` | `_service()` constructs `ProviderSettings`; that object validates token shape and distinctness. | The Hugging Face Space reader and artifact writer consume separate token fields and fixed resource allowlists. |
| `RUNPOD_API_KEY` | `provider_adapter_runpod._runpod_key()` reads and validates the RunPod Secret at each fixed relay operation. | `runpod_relay.relay()` receives one bearer value for the pinned RunPod API origin and fixed route. The provider adapter composition root never reads the key. |
| `GPU_CONTROL_*` in Sandbox/staging entrypoints | `custom_sandbox_entrypoint.py` and `custom_training_stage_entrypoint.py` consume bounded per-run projected values. | These are execution inputs, not deployment credentials; they must be inventoried with the run-plan projection and sandbox boundary. |

Modal Secret names attached to `provider_adapter_api` are deployment resource
references, not environment values. This table describes source-level
consumers only; it does not establish which named Modal Secrets or provider
credentials are currently configured in the account.

## Owner-selected training sandbox environment

These are per-run values, projected only after the owner-selected plan has
passed validation. They are not deployment configuration. The stage process
has bounded GitHub/PyPI egress and may receive a short-lived repository token;
the user-code GPU sandbox has network access blocked and receives no provider
or GitHub credential.

| Sandbox boundary | Projected values | Source | Consumer |
| --- | --- | --- | --- |
| Trusted CPU source staging | `GPU_CONTROL_REPOSITORY`, `GPU_CONTROL_COMMIT`, `GPU_CONTROL_RUN_ID` | Validated owner plan; `custom_training_sandbox.create_training_stage_sandbox()` | `custom_training_stage_entrypoint.py` validates identity and calls the fixed staging flow. |
| Trusted CPU source staging only | Optional `GPU_CONTROL_SOURCE_TOKEN` | Short-lived repository-scoped GitHub App token supplied to the staging call | `custom_training_stage_entrypoint.py` passes it to `custom_training_stage.stage_to_mounts()`; it is omitted from the GPU sandbox. |
| Network-isolated GPU sandbox | `GPU_CONTROL_COMMIT`, `GPU_CONTROL_RUN_ID`, `GPU_CONTROL_ENTRYPOINT`, `GPU_CONTROL_PYTHON_VERSION`, `GPU_CONTROL_MANIFEST_SHA256`, `GPU_CONTROL_LOCK_SHA256`, `GPU_CONTROL_DEPENDENCIES_LOCK`, `GPU_CONTROL_WHEELHOUSE`, `GPU_CONTROL_GPU_PROFILE`, `GPU_CONTROL_RUNTIME_SECONDS` | Validated plan plus the verified staged manifest/lock; `custom_training_sandbox.create_training_sandbox()` | `custom_sandbox_entrypoint.py` checks runtime/Python identity and passes only the fixed values to `custom_training_job.run_custom_training()`. |

`test_custom_training_sandbox.py` checks that both projected key sets exactly
match their entrypoint readers and preserves an explicit allowlist for each
boundary. It also asserts that `GPU_CONTROL_SOURCE_TOKEN` never enters the GPU
sandbox. This check covers the owner-selected training stage and sandbox; it
does not describe provider-runtime container environments.

## Fixed Modal CPU workload environment

`modal/app.py` creates the fixed TinyStories Sandbox from the validated
request. It projects only the values that
`workloads/tiny_stories_inference/inference.py` reads:
`GPU_CONTROL_RUN_ID`, `GPU_CONTROL_SOURCE_SHA`,
`GPU_CONTROL_PLAN_FINGERPRINT`, `GPU_CONTROL_PARAMETERS_JSON`, and
`GPU_CONTROL_RUNTIME_SECONDS`. The image fingerprint remains validated and
returned by the authenticated adapter but is not sent into the workload
process. `test_modal_sandbox_environment.py` enforces exact producer/consumer
key equality in Python 3.12 CI.

## Legacy Gateway local CPU workload environment

The legacy local container backend is separate from Sites and Modal runtime
configuration. `gateway/gpu_gateway/local_backend.py` projects exactly
`GPU_CONTROL_RUN_ID`, `GPU_CONTROL_SOURCE_SHA`,
`GPU_CONTROL_PLAN_FINGERPRINT`, `GPU_CONTROL_RUNTIME_SECONDS`, and
`GPU_CONTROL_PARAMETERS_JSON` into the fixed CPU container. The container's
`supervise.py` forwards only those five values to `smoke.py`; ambient GitHub,
AWS, database, and other credentials are not inherited. The backend test and
supervisor test now assert exact key sets at both boundaries. The separate
`GATEWAY_LOCAL_CPU_POLICY_FILE` admission-policy path is owned by
`admission.py` and guarded independently.

The host-side Docker CLI environment has a separate owner: `LocalContainerBackend._docker_env()`
passes only `PATH`, `HOME`, fixed `LANG=C`, and the explicitly supported
`DOCKER_HOST`, `DOCKER_CONTEXT`, `DOCKER_CONFIG`, `DOCKER_TLS_VERIFY`, and
`DOCKER_CERT_PATH` controls. Bounded log retrieval requires that explicit
environment instead of maintaining a second fallback copy. Its test rejects
ambient GitHub, AWS, and database credentials.

## Gateway deployment environment templates

`gateway/tests/test_configuration_ownership.py` records the exact checked-in
`gateway/deploy/*.env.example` file set and the variable names shown by each
template, preventing examples from silently losing or gaining settings. Every
listed name must belong to the Gateway Settings factory, workload registry,
local CPU policy, artifact-capacity utility, or the Modal SDK credential
reader. Every Gateway Settings, registry, local CPU policy, artifact-capacity,
and Modal SDK environment name must also appear in a
template or an explicit exclusion. Exclusions cover the
legacy `DATABASE_URL` fallback (deployments use `GATEWAY_DATABASE_URL`), the
legacy singular `GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_ID` (deployments use the
key-ID set), inline `GATEWAY_WORKLOADS_JSON` (deployments use the file path),
and paid/credit authorization settings that the Gateway rejects because that
integration is not implemented. Token IDs and secrets are both required to be
empty or placeholders in templates. The parser rejects malformed or
repeated assignments and accepts only empty values or placeholders for known
secret-bearing keys; failure messages never include a value. This is a
source-template contract only: it does not prove
hosted environment values, secret-manager grants, deployed revisions, or
provider-account state. Hosted Sites bindings and effective runtime
configuration remain separate A11 work.

### Gateway runtime setting inventory

This is the source-level inventory for the legacy Gateway. “Default” means
the parser's behavior when a variable is absent; it does not describe the
value on any deployed host. Secret values are never recorded here. The
configuration ownership test requires every Gateway environment name to
appear in this subsection, including settings rejected as unimplemented.

| Setting names | Parser default when absent | Owner and validation / consumer |
| --- | --- | --- |
| `GATEWAY_PUBLIC_URL` | `http://127.0.0.1:8000` | `Settings.from_environment()`; origin-only URL, HTTPS when hosted; builds the MCP resource URL. |
| `GATEWAY_DATABASE_URL`, `DATABASE_URL` | `sqlite:///./gateway-local.db` | `Settings.from_environment()`; scoped name wins and the generic name is a legacy fallback; hosted mode requires durable PostgreSQL. Used by API, worker, migration, and recovery units through process-specific files. |
| `GATEWAY_OIDC_ISSUER`, `GATEWAY_OIDC_JWKS_URL`, `GATEWAY_OIDC_AUTHORIZATION_ENDPOINT`, `GATEWAY_OIDC_TOKEN_ENDPOINT`, `GATEWAY_OIDC_CLIENT_ID`, `GATEWAY_OIDC_CLIENT_SECRET`, `GATEWAY_COOKIE_KEY` | Empty string | `Settings.from_environment()`; configured OIDC URLs must use HTTPS and a hostname, without embedded credentials or fragments. `auth_ready` and `web_auth_ready` expose completeness; OAuth and browser login consume the relevant fields. The client secret and cookie key are secret settings. |
| `GATEWAY_ALLOWED_SUBJECTS` | Empty tuple | `Settings.from_environment()`; comma-separated values are trimmed and empty entries omitted; the HTTP authentication owner checks allowed subjects. |
| `GATEWAY_CLIENT_IP_MODE`, `GATEWAY_TRUSTED_PROXY_CIDRS`, `GATEWAY_CLIENT_IP_HASH_KEY` | `direct`, empty tuple, and the explicitly unsafe local-development placeholder | `Settings.from_environment()` and `validate_api_security()`; proxy CIDRs are valid only in `trusted_proxy` mode, and hosted API mode requires an explicit supported client-IP mode plus a unique key of at least 32 bytes. The key is secret. |
| `GATEWAY_HOSTED`, `GATEWAY_ENABLE_MODAL`, `GATEWAY_ENABLE_RUNPOD_BRIDGE`, `GATEWAY_ENABLE_RUNPOD_EVIDENCE`, `GATEWAY_ENABLE_KAGGLE`, `GATEWAY_ENABLE_KAGGLE_EVIDENCE`, `GATEWAY_ENABLE_HUGGINGFACE_SPACE`, `GATEWAY_ENABLE_HUGGINGFACE_SPACE_EVIDENCE` | `false` | `Settings.from_environment()`; all use the shared strict boolean parser and reject values other than `true` or `false`. The provider flags gate their respective Gateway route or evidence integrations. |
| `GATEWAY_MAX_INFLIGHT`, `GATEWAY_MAX_JOB_COST_USD` | `1`, `$1` | `Settings.from_environment()`; `validate()` bounds concurrency to 1–10 and cost to a finite value greater than zero and no more than `$100`; consumed by Gateway admission and execution planning. These Gateway-local ceilings are not the Sites provider budgets. |
| `GATEWAY_ARTIFACT_DIR`, `GATEWAY_ARTIFACT_MIN_FREE_BYTES` | Empty path, `0` bytes | `ArtifactCapacitySettings.from_environment()` is shared by Gateway settings and the capacity monitor. `capacity.env.example` is their only deployment-template owner; admission and monitoring apply their separate write/read checks. |
| `GATEWAY_WORKLOADS_JSON`, `GATEWAY_WORKLOADS_FILE` | Both unset | `workload_config.py` owns registry loading; inline JSON is for local/test use, while deployment units use the file path. The registry source is captured once for readiness and exact-match checks. |
| `GATEWAY_LOCAL_CPU_POLICY_FILE` | Bundled `gateway/policies/local-cpu.json` | `admission.py` owns path resolution and the fail-closed admission read; deployments may provide an operator-owned absolute path. |
| `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET` | Unset | Modal SDK credential lookup in the worker process; deployment examples keep both empty or redacted. They are provider credentials and are not parsed into `Settings`. |
| `RUNPOD_API_KEY`, `GATEWAY_RUNPOD_ACCOUNT_SCOPE_ID`, `GATEWAY_RUNPOD_FACTORY` | Empty string | `Settings.from_environment()` owns the API key and scope; enabled RunPod evidence requires a worker-only key and signing key. The factory is loaded only by the worker and recovery supervisor. The key is secret. |
| `KAGGLE_API_TOKEN`, `GATEWAY_KAGGLE_USERNAME`, `GATEWAY_KAGGLE_STAGING_ROOT`, `GATEWAY_KAGGLE_SOURCE_CACHE_ROOT` | Empty string | `Settings.from_environment()`; enabled Kaggle execution requires a token, canonical username, absolute staging root, and—when supplied—absolute source-cache root. The token is secret. |
| `HF_ARTIFACT_WRITE_TOKEN`, `HF_SPACE_READ_TOKEN`, `GATEWAY_HF_ARTIFACT_REPOSITORIES`, `GATEWAY_HF_SPACE_ALLOWLIST` | Empty string / empty tuple | `Settings.from_environment()`; configured Hub repositories must be unique `owner/name` entries, and enabling Spaces requires a nonempty unique `owner/name` allowlist. Artifact-write and Space-read tokens must differ when both exist. Tokens are secret and serve separate roles. |
| `GATEWAY_MODAL_APP` | `gpu-control` | `Settings.from_environment()`; selects the Modal application used by the legacy worker integration. |
| `GATEWAY_PROVIDER_EVIDENCE_PUBLIC_KEYS_JSON`, `GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_B64`, `GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_ID` | `{}`, unset, empty string | `Settings.from_environment()` and the provider-evidence key parser; the signing key must match a trusted key ID, and enabled provider evidence requires its worker-only signer. Private key material is secret. |
| `GATEWAY_CANDIDATE_RECEIPT_PUBLIC_KEYS_JSON`, `GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_B64`, `GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_ID`, `GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_IDS` | `{}`, unset, empty string, empty tuple | `Settings.from_environment()` and the candidate-receipt key parser; signing IDs must name trusted adapter keys whose public keys match the private key. The singular ID is a legacy alias for the key-ID set. Private key material is secret. |
| `GATEWAY_PROVIDER_ACCOUNT_SCOPE_HMAC_KEY_B64` | Empty string | `Settings.from_environment()` and the bounded HMAC-key parser; optional provider-account scope key, secret. |
| `GATEWAY_SITES_DELEGATION_KEY_ID`, `GATEWAY_SITES_DELEGATION_HMAC_KEY_B64` | Empty string | `Settings.from_environment()`; the identifier is required with the key and forbidden without it. The HMAC key is secret. |
| `GATEWAY_PAID_AUTHORIZATION_ISSUER`, `GATEWAY_PAID_AUTHORIZATION_POLICY_VERSION`, `GATEWAY_PAID_AUTHORIZATION_PUBLIC_KEYS_JSON`, `GATEWAY_CREDIT_AUTHORIZATION_ISSUER`, `GATEWAY_CREDIT_AUTHORIZATION_POLICY_VERSION`, `GATEWAY_CREDIT_AUTHORIZATION_PUBLIC_KEYS_JSON` | Empty string | Explicitly unsupported Gateway inputs. `Settings.from_environment()` rejects any nonempty value because paid and provider-credit authorization are not integrated into this runtime. The pure verifier utilities do not make these settings active. |

`GATEWAY_RUNPOD_FACTORY` is deliberately isolated in
`worker-provider.env.example`, loaded only by the worker and recovery
supervisor. It selects an installed Python adapter factory, so it is not
injected into the API, migration, or capacity-monitor processes.

The artifact storage root and headroom threshold are defined only by
`capacity.env.example` and read by every Gateway Settings process plus the
capacity monitor. The deploy-unit test checks that each consumer loads the same
file; the template inventory rejects a second owner for either key. On an
existing host, provision the matching `/etc/gpu-control/capacity.env` before
restarting any updated Gateway unit. Keep it root-owned with mode `0600`; the
systemd manager reads it before dropping service privileges. No provider or
database credentials belong in this file.

The shared read-only mount identity and free-byte probes are owned by
`gpu_gateway/artifact_filesystem.py`. The Gateway admission path retains its
additional write-permission probe; the separate capacity monitor stays
read-only. AST contracts require both to use the shared checks and keep the
`statvfs` implementation in one place.

### Gateway worker cryptographic configuration boundary

The normal worker signs provider-evidence and candidate-receipt envelopes and
derives opaque RunPod account-scope IDs. Their Ed25519 private keys and the
provider-account-scope HMAC key are held in the dedicated
`gateway/deploy/worker-crypto.env.example` boundary; the systemd manager loads
this file only for `gpu-control-worker.service`. The separate
`gateway/deploy/provider-evidence.env.example` contains evidence-lane switches
and its optional provider credential, and is also loaded only by that worker.
Both files are installed as `root:root` mode `0600`. The recovery supervisor
does not load the cryptographic settings file. This limits routine environment
exposure, but it is not a hard compromise boundary because Worker and
Supervisor both join Docker's host-root-equivalent socket group. A future hard
boundary requires distinct host identities or a restricted cleanup broker.
The public trust maps, maximum job cost estimate, and Modal application name
remain non-secret settings in `gateway.env`; the cost value is an application
estimate bound, not a provider billing stop.

`Settings.from_env()` performs one Base64 decode for each private signing-key
environment variable; `key_config.load_ed25519_private_key` owns PEM and
Ed25519 validation. The candidate receipt and provider evidence settings keep
distinct key IDs and public trust maps. `worker_recovery.py` consumes the
candidate-receipt signer; provider-evidence collection consumes its separate
signer. The deployment-unit contract verifies the file, group, and environment
boundaries. The optional legacy singular candidate-receipt key ID and current
key-ID tuple are combined, order-preserving deduplicated, and validated by
`Settings._configured_candidate_receipt_signing_key_ids`; both startup
validation and provider-specific signer selection consume this one projection.
An AST guard prevents a second normalization copy.

## Provider-runtime workload environments

These values live inside the external provider workload or Space. They do not
share the Modal adapter's deployment environment merely because their names
refer to the same provider.

| Runtime boundary | Setting | Owner and source | Consumer and meaning |
| --- | --- | --- | --- |
| Owner-selected dependency wheel download | `PATH`, `HOME`, `PIP_CONFIG_FILE`, `PIP_NO_INPUT`, `PIP_DISABLE_PIP_VERSION_CHECK`, `PIP_NO_CACHE_DIR`, `PYTHONNOUSERSITE`, `LC_ALL` | Exact dictionary in `custom_training_dependencies.download_locked_wheels()`; `PATH` is fixed to `/usr/local/bin:/usr/bin:/bin`, and no ambient process environment is copied. | `pip download` retrieves only hash-pinned binary wheels; `test_custom_training_dependencies.py` asserts the complete environment and rejects ambient `PATH`/credential inheritance. |
| Kaggle submission subprocess | `KAGGLE_API_TOKEN` | Modal `provider_runtime/kaggle_backend._default_runner()` projects the credential after `ProviderSettings` validation. | Kaggle CLI authenticates the submitted notebook/kernel. The subprocess receives only this credential and its explicit basic environment allowlist. |
| Kaggle submission subprocess | `PATH`, `TMPDIR`, `LANG`, `LC_ALL`, `TZ`, `SSL_CERT_FILE`, `SSL_CERT_DIR`, `REQUESTS_CA_BUNDLE`, `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY`, `http_proxy`, `https_proxy`, `no_proxy` | `KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS` in `provider_runtime/kaggle_backend.py` | `_default_runner()` forwards only present allowlisted process settings, then adds the Kaggle token and a fresh temporary `HOME`. The provider-runtime CI suite adjacent to the canonical implementation checks the complete child environment key set and credential exclusions. |
| Kaggle kernel output | `GPU_CONTROL_OUTPUT_DIR` | Kaggle workload itself; defaults to `/kaggle/working/gpu-control-output`. | `provider_runtime/workloads/orbitune-kaggle-100/train.py` selects the output directory for checkpoint and result files; it is a per-run path, not a deployment secret. |
| Hugging Face ZeroGPU Space | `GPU_CONTROL_HF_ARTIFACT_REPO` | The reviewed Space deployment's own environment; the app validates it against the immutable workload registry. | The Space app constrains which private artifact repository may be read. |
| Hugging Face ZeroGPU Space | `HF_READ_TOKEN` | A read-only token configured on the Space itself, as documented in its README. | `hf_hub_download()` reads the exact immutable artifact reference. This is separate from adapter-side `HF_SPACE_READ_TOKEN` (Space API access) and `HF_ARTIFACT_WRITE_TOKEN` (artifact upload); the permissions and recipients differ, so the settings remain distinct. |
| RunPod Serverless fixed canary wrapper | `GPU_CONTROL_SOURCE_SHA`, `GPU_CONTROL_IMAGE_DIGEST` | Immutable image profile baked into the registered endpoint environment. | `workloads/runpod-gpu-canary/serverless_handler.py` compares both against the exact input before starting the fixed wrapper. |
| RunPod root-owned completion signer | `GPU_CONTROL_COMPLETION_KEY_B64`, `GPU_CONTROL_COMPLETION_KEY_ID`, `GPU_CONTROL_IMAGE_DIGEST`, `GPU_CONTROL_SOURCE_SHA`, `GPU_CONTROL_EXECUTION_NAME` | Exact `RunPodCompletionLaunch.provider_environment()` projection, consumed by the root-owned `run_registered_workload.py`. The plan fingerprint and nonce travel as command-line arguments. | The signer removes the key and key ID from its environment and starts the unprivileged GPU probe with only `PATH`, `PYTHONUNBUFFERED`, and `PYTHONDONTWRITEBYTECODE`; it attaches the resulting evidence and HMAC afterward. |

This is a source-level ownership inventory only. It does not verify whether any
external Kaggle or Hugging Face setting/token is currently configured.

## Deployment resource references and CI credentials

These are source-level resource references, not evidence that a resource
currently exists in a hosted account. Secret values and account state were not
read.

| Runtime owner | Declared external resource | Source-level attachment or use | State not established here |
| --- | --- | --- | --- |
| Modal provider adapter | Secrets `gpu-control-worker` and `gpu-control-provider-adapter-auth` | `modal_resource_identity.py` owns both names; `provider_adapter.py` attaches both only to `provider_submit_worker` and `provider_adapter_api`. The former supplies provider credentials; the latter supplies the adapter request-signing key and key ID. `test_modal_resource_ownership.py` locks the complete source attachment set. | Whether these named Secrets exist, which values they contain, or whether the deployed functions match source. |
| Modal provider adapter | App `gpu-control-provider-adapter`; Volumes `gpu-control-provider-adapter-data`, `gpu-control-owner-training-source`, `gpu-control-owner-training-checkpoints` | `modal_resource_identity.py` owns the provider resource ID, derived App name, and Volume names; `provider_adapter.py` declares them with `create_if_missing=True` and mounts shared provider/source/checkpoint state. `custom_training_plan.py` re-exports the provider resource ID. | Whether the named App or Volumes exist, their contents, lifecycle/retention settings, or account binding. |
| Modal provider adapter | Dicts `gpu-control-provider-adapter-nonces`, `gpu-control-provider-adapter-submissions` | `modal_resource_identity.py` owns the names; `provider_adapter.py` declares the stores with `create_if_missing=True` for replay protection and submission claims. | Current records, availability, or retention configuration. |
| Modal GPU canary | `gpu-control-modal-gpu-canary/run_canary` | `workload_registry.py` owns the registered provider resource ID; `modal_gpu_backend.py` derives its function lookup from it. A source contract verifies the ID against the function declared in `gpu_canary.py`, whose isolated deployment image does not import the control-plane registry. | Whether the named app or function is currently deployed in Modal. |
| Modal MAP app | App `gpu-control-map-training`; functions `train_map`, `read_map_checkpoint`; volumes `gpu-control-map-corpus`, `gpu-control-map-checkpoints` | `contracts/map-training-identity.json` is the canonical identity source; generated `map_training_identity.py` bindings provide the names, and `map_training_configuration.py` re-exports them to app/backend consumers. The corpus Volume remains app-local. | Whether the named app, functions or volumes exist in Modal, or whether the volumes contain data. |
| GitHub Actions image publishing | Workflow-scoped `GITHUB_TOKEN` | `publish-map-training.yml` and `publish-runpod-canary.yml` use the generated token to authenticate to GHCR only in main-branch image-publish jobs; the pull-request RunPod job builds without publishing. RunPod canary checkout does not persist credentials into local Git configuration. | Repository/org policy and actual token grants at run time. |
| ChatGPT Sites deployment | `.openai/hosting.json` owns the Sites `project_id`, D1 alias `DB`, R2 alias `BUCKET`, and MCP capability. `scripts/validate-artifact.mjs` checks the manifest's exact minimal schema and that the built artifact copies it byte-for-byte. | Hosted D1/R2 resource IDs, secret values, environment revisions, and deployment state. The repository has no Wrangler config; it is not the Sites deployment authority. |

### GitHub Actions workflow inputs and environment

`.github/workflows/*.yml` is the authority for workflow-only environment
values and their scopes. `tests/test_workflow_security.py` parses the workflow
files and requires the complete set of names, values, and job/service/step
scopes to match an explicit inventory; adding a workflow or moving a variable
to a broader scope requires an intentional contract update. This is a source
configuration check, not a read of GitHub repository/org policy or an observed
run-time token grant.

| Workflow-owned values | Scope and purpose | Boundary |
| --- | --- | --- |
| `MIGRATION_BASE_SHA` | CI `sites-worker` job; selects the base for append-only migration comparison. | Derived from the triggering PR, merge group, or push event. |
| `GPU_CONTROL_SECRET_SENTINEL` | One reference-workload test step; sentinel value for container secret-isolation verification. | Deliberately a test fixture, not a credential. |
| `TARGET_REPO`, `TARGET_SHA`, `DOCKERFILE_PATH`, `GPU_PROFILE`, `MAX_RUNTIME_MINUTES`, `MAX_COST_USD` | Manual dry-run validation job; forwards only the dispatch inputs to source/policy validation. | No resource creation; actual workflow is main-only and the token is separately scoped to the single source-verification step. |
| `PYTHONPATH` | Individual Gateway contract-test steps. | Test import path only. |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `GATEWAY_TEST_DATABASE_URL` | Local PostgreSQL contract-test service and job. | Fixed ephemeral test database values; not production credentials. |
| `RUN_ID` | Project cleanup step only. | Names the workflow's local test container for cleanup. |
| `MAP_SOURCE_REVISION`, `MAP_PYTHON_BASE` | Manual main-only MAP image publication job. | Pin the source commit and base image digest; do not contain provider credentials. |
| `SOURCE_REVISION` | RunPod canary PR build job or main-only image-publish job. | PR builds have push disabled; the publication job is manual and main-only. |

The automatically supplied `github.token` is exposed as `GITHUB_TOKEN` only to
the dry-run source-verification step and the separately authorized, sanitized
Project issue-report step. GHCR login actions receive `${{ secrets.GITHUB_TOKEN
}}` only in the manual image-publish jobs, which declare `contents: read` and
`packages: write`; it is not exported as a job environment variable. The
credential-free workload execution job has no token. These source checks do
not verify the effective permissions configured in GitHub at runtime.

The table intentionally separates repository declarations from platform
configuration. An absent manifest means this inventory cannot mechanically
prove hosted bindings or secret provisioning; those require a read-only
platform-state audit rather than inference from names in source.

`DB` and `BUCKET` are platform-injected resource capabilities, not scalar
configuration settings. D1 access remains distributed among domain modules;
R2 reads, writes, and deletes are owned by `run_artifacts.js` and separately
guarded. The current Worker scan does not claim to analyze aliased `env`
objects or dynamic property names.

## CI-only environment and token scope

The names below are inventory only; this document records no values. The exact
set is checked against workflow declarations by `tests/test_workflow_security.py`.

| Runtime owner | Environment names | Purpose |
| --- | --- | --- |
| GitHub Actions workflows | `DOCKERFILE_PATH`, `EXPECTED_MAP_SHA`, `GATEWAY_TEST_DATABASE_URL`, `GITHUB_TOKEN`, `GPU_CONTROL_SECRET_SENTINEL`, `GPU_PROFILE`, `MAP_PYTHON_BASE`, `MAP_SOURCE_REVISION`, `MAX_COST_USD`, `MAX_RUNTIME_MINUTES`, `MIGRATION_BASE_SHA`, `POSTGRES_DB`, `POSTGRES_PASSWORD`, `POSTGRES_USER`, `PYTHONPATH`, `RUN_ID`, `SOURCE_REVISION`, `TARGET_REPO`, `TARGET_SHA` | CI-only test, build, and publish inputs. |

## Project Checks runner environment

The command module's event contract, runner entrypoint environment and the
workflow's explicit token handoff are kept in sync by the same executable
inventory test.

| Runtime owner | Environment names | Purpose |
| --- | --- | --- |
| `project_control.command.validate_event` + `project_control.runner.main` + `project_control.execution.clean_environment` | `GITHUB_ACTOR_ID`, `GITHUB_EVENT_NAME`, `GITHUB_EVENT_PATH`, `GITHUB_REF`, `GITHUB_REPOSITORY`, `GITHUB_RUN_ATTEMPT`, `GITHUB_RUN_ID`, `GITHUB_SHA`, `GITHUB_TOKEN`, `PATH`, `RUNNER_TEMP` | Sanitized event identity, isolated runner paths, bounded container execution, and report-only GitHub API access. |

## CI token permission scopes

Workflow permission scopes are explicit and checked against this table. A
permission absent from this list must not be added implicitly.

| Workflow | Scope | Permission | Access | Purpose |
| --- | --- | --- | --- | --- |
| `ci.yml` | `workflow` | `contents` | `read` | Checkout and verification. |
| `dry-run.yml` | `workflow` | `contents` | `read` | Checkout and verification. |
| `gateway-ci.yml` | `workflow` | `contents` | `read` | Checkout and verification. |
| `project-checks-ci.yml` | `workflow` | `contents` | `read` | Checkout and verification. |
| `project-checks.yml` | `workflow` | `contents` | `read` | Checkout event source. |
| `project-checks.yml` | `job:execute` | `contents` | `read` | Read source in isolated execution. |
| `project-checks.yml` | `job:report` | `contents` | `read` | Checkout sanitized report context. |
| `project-checks.yml` | `job:report` | `issues` | `write` | Publish sanitized result. |
| `publish-map-training.yml` | `workflow` | `contents` | `read` | Checkout and verify pinned source. |
| `publish-map-training.yml` | `job:publish` | `contents` | `read` | Build from repository source. |
| `publish-map-training.yml` | `job:publish` | `packages` | `write` | Publish the pinned training image. |
| `publish-runpod-canary.yml` | `workflow` | `contents` | `read` | Checkout and verify pinned source. |
| `publish-runpod-canary.yml` | `job:publish` | `contents` | `read` | Build from repository source. |
| `publish-runpod-canary.yml` | `job:publish-image` | `contents` | `read` | Build from repository source. |
| `publish-runpod-canary.yml` | `job:publish-image` | `packages` | `write` | Publish the pinned canary image. |

## Sites Worker settings

The table below explains each setting domain; the JSON contract above owns the
exact setting names and source modules. The architecture check requires this
table to list exactly the contract names plus the separately allowlisted
computed account-evidence bindings.

| Domain | Binding names | Kind / provider / stage | Default and validation owner |
| --- | --- | --- | --- |
| ChatGPT owner boundary | `GPU_CONTROL_ALLOWED_USER_IDS` | Owner allowlist; Sites request authentication | Missing or unmatched identity denies access; `mcp_request_auth.js` parses and checks it. |
| GitHub App and repository access | `GITHUB_APP_ID`, `GITHUB_APP_SLUG`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET`, `GITHUB_APP_OAUTH_CALLBACK_URL`, `GITHUB_APP_TOKEN_ENCRYPTION_KEY` | GitHub App identity, OAuth, signing and token-encryption settings; Sites deployment | No usable fallback; `github_app_jwt.js`, `github_user_oauth.js`, and `github_user_token_vault.js` validate their respective values. `github_app_configuration.js` composes readiness. Incomplete configuration disables connection. |
| Modal CPU profile and transport | `CPU_WORKLOAD_ADMISSION_ENABLED`, `CPU_WORKLOAD_REPOSITORY`, `CPU_WORKLOAD_SOURCE_SHA`, `CPU_WORKLOAD_IMAGE_DIGEST`, `MODAL_WORKLOAD_IMAGE_FINGERPRINT`, `MODAL_API_URL`, `MODAL_PROXY_TOKEN_ID`, `MODAL_PROXY_TOKEN_SECRET` | Fixed CPU workload profile and authenticated Modal control API; Sites deployment | Admission is off unless `modal_cpu_policy.js` sees literal `true`. `modal_cpu_configuration.js` validates repository/source/image identity; `modal_http_client.js` requires the pinned HTTPS origin and well-formed proxy token identifiers. Missing configuration reports unavailable. |
| Modal GPU account evidence and admission | `MODAL_GPU_WORKLOAD_ADMISSION_ENABLED`, `MODAL_GPU_ACCOUNT_EVIDENCE_JSON`; D1 `modal_gpu_admission_policy` workspace row | GPU workload admission gate and short-lived operator-observed Modal account evidence; Sites deployment and Sites D1 | `modal_gpu_policy.js` owns the environment kill switch plus the D1 workspace bit and reports them separately; workload admission is enabled only when both are available and true. Provider budget projection does not read the admission row. The fixed T4 evidence key is allowlisted by `modal_account_evidence.js`, which rejects absent, expired, mismatched, oversized, or malformed evidence; no evidence means unavailable. See ADR 0229. |
| MAP fixed training profile and account evidence | `MAP_TRAINING_ADMISSION_ENABLED`, `MAP_TRAINING_SOURCE_SHA`, `MAP_TRAINING_MODAL_IMAGE_ID`, `MAP_TRAINING_IMAGE_DIGEST`, `MAP_TRAINING_HOURLY_MICROUSD`, `MAP_TRAINING_QUOTE_EXPIRES_AT`, `MAP_TRAINING_RUNTIME_SECONDS`, `MAP_TRAINING_MONTHLY_MICROUSD`, `MAP_TRAINING_CONTROL_PLANE_SHA`, `MAP_TRAINING_ACCOUNT_EVIDENCE_JSON` | Fixed MAP source/image/rate/runtime, admission, authorization identity, and short-lived Modal L4 evidence; Sites deployment | Admission requires literal `true`. `map_training_configuration.js` owns profile parsing, `training_security_configuration.js` owns the immutable control-plane identity, and `modal_account_evidence.js` owns the allowlisted computed evidence read. Plan and submission boundaries reject invalid or mismatched profile data. |
| Owner-selected training profile | `OWNER_TRAINING_RUNTIME_IMAGE_ID`, `OWNER_TRAINING_HOURLY_MICROUSD`, `OWNER_TRAINING_STAGING_HOURLY_MICROUSD`, `OWNER_TRAINING_QUOTE_EXPIRES_AT`, `OWNER_TRAINING_MAX_RUNTIME_SECONDS`, `OWNER_TRAINING_MAX_COST_MICROUSD`, `OWNER_TRAINING_MONTHLY_MICROUSD`, `OWNER_TRAINING_ADMISSION_ENABLED` | Modal owner-selected training image, price, budget, runtime and admission; Sites deployment | No profile fallback; `training_runtime_profile.js` is the only binding reader. Admission requires literal `true`; capability and exact-plan validation enforce numeric bounds and quote expiry. |
| Modal provider-adapter transport | `PROVIDER_ADAPTER_URL`, `PROVIDER_ADAPTER_HMAC_KEY_B64`, `PROVIDER_ADAPTER_KEY_ID`, `PROVIDER_ADAPTER_PROXY_TOKEN_ID`, `PROVIDER_ADAPTER_PROXY_TOKEN_SECRET` | Fixed authenticated Sites-to-Modal adapter transport; Sites deployment | No default credentials; `provider_adapter_client.js` pins the adapter host and validates key/token formats and HMAC key length. Invalid or incomplete configuration makes the adapter unavailable. |
| RunPod profile and transport selection | `RUNPOD_API_KEY`, `RUNPOD_WORKLOAD_IMAGE`, `RUNPOD_GPU_ID`, `RUNPOD_SERVERLESS_HOURLY_PRICE_USD`, `RUNPOD_SERVERLESS_GPU_POOL_ID`, `RUNPOD_WORKLOAD_SOURCE_SHA`, `RUNPOD_USE_PROVIDER_ADAPTER` | RunPod fixed workload profile and direct-versus-relay selection; Sites deployment | `runpod_configuration.js` validates immutable image/source, catalog-owned endpoint, GPU, pool, price ceiling and credential/relay selection. The endpoint ID is defined in `workloads/provider-catalog.json` and generated for Worker and Modal; it is not separately configured. Missing or malformed runtime profile settings do not produce a usable profile. |
| RunPod admission and account state | `RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED`, `RUNPOD_WORKLOAD_ADMISSION_ENABLED`, `RUNPOD_ACCOUNT_SCOPE_ID`, `RUNPOD_ACCOUNT_SCOPE_HMAC_KEY_B64`, `RUNPOD_STATE_KEY_B64` | RunPod admission, provider-account lease identity, and encrypted completion-key state; Sites deployment | Admission requires literal `true` for both transport verification and workload gate in `runpod_admission.js`. `runpod_lifecycle.js` consumes account-scope and state keys; downstream cryptographic operations reject malformed key material. |

All rows above are deployment-time Sites settings. Per-run plan fields are not
deployment settings: they are validated against their immutable plan and
projected into a bounded workload environment by the execution path.

Google Colab has no active Sites Worker setting or configuration owner. Its
historical migrations remain append-only, and any old cached operation name is
rejected as `PROVIDER_RETIRED`; external Google credentials and runtime state
are not represented by this source inventory. The former configuration owner
decision is historical and superseded by
[ADR 0142](decisions/0142-authoritative-colab-retirement.md).

## Remaining inventory work

- **Modal Python adapter:** every statically named environment read is guarded
  by `sites/gpu-control-sites/contracts/modal-environment-ownership.json`.
  MAP and owner-selected adapter profile
  projections now come from their domain owners. Passing the full process
  environment is restricted to five named domain readers in
  `provider_adapter.py`; `test_configuration_ownership.py` follows `os.environ`
  aliases and direct `os.environ` imports and rejects new handoff targets. The
  profile projection tests continue to require exact key sets. Adapter HMAC key
  reads and signed-envelope/replay validation belong to
  `provider_adapter_auth.py`;
  the owner-selected wheel-download subprocess now receives a fixed exact
  environment. MAP Modal resource identities come from the generated
  `contracts/map-training-identity.json` contract;
  `map_training_configuration.py` re-exports those generated bindings. App, Volume, Dict, and Secret declaration
  sites are now inventoried and guarded by `test_modal_resource_ownership.py`;
  the isolated canary remains a separately tested boundary. MAP and owner
  profile projections are checked against their domain-owned keys; Kaggle's
  computed child-process projection is checked against the declared static
  reader inventory and exact subprocess key set (ADR 0060). These checks cover
  declared projections, not arbitrary computed environment-key dataflow. CI
  workflow values and scopes are source-inventoried under A313. Remaining work
  covers deployment ownership and hosted resource verification without
  inferring credential state.
- **Legacy Gateway:** `Settings.from_env()` in `gateway/gpu_gateway/config.py`
  parses its deployment settings, delegating the shared artifact root and
  headroom pair to `ArtifactCapacitySettings` in
  `gateway/gpu_gateway/artifact_capacity_config.py`, which is also used by the
  capacity monitor. The workload source is
  owned by `WorkloadRegistrySource`/`workload_registry_source()` in the same
  module; the worker consumes one captured source for readiness and exact
  registry match. An AST contract derives the parser's setting names and
  requires direct environment reads for those names to remain in `config.py`;
  it also protects the workload-registry inputs. The scanner covers
  `os.getenv`, `os.environ.get`, aliases of `os.environ`, and literal
  `os.environ[...]` access. A separate AST contract requires
  `GATEWAY_LOCAL_CPU_POLICY_FILE` to be read only by `admission.py`, which owns
  resolving the operator policy path and its default. `PATH`, `HOME`, and
  `LANG` are child-process environment controls owned by the local backend;
  these runtime inputs are not deployment settings parsed by
  `Settings.from_env()`. A255 also restricts process-environment access to the
  four explicit Gateway owners and recognizes imported aliases for `os`,
  `environ`, and `getenv`. The PAID/CREDIT envelope verifiers are isolated
  utilities with injected key maps, not runtime providers; their former env
  settings are rejected at startup (A257). This service is not the Sites
  runtime, and its retirement remains an open external-consumer decision.
- **Local CLI:** `GITHUB_TOKEN` is an optional credential read only by
  `src/gpu_control/source.py` to improve GitHub API rate limits while verifying
  public sources. It does not grant private-repository access or relax the
  exact-commit checks. `tests/test_configuration_ownership.py` guards this
  single-reader boundary. CI scopes its GitHub token to the source-verification
  step (`tests/test_workflow_security.py`). The CLI `--policy` option is an
  explicit user-supplied file argument, not an environment setting; when
  omitted, it uses the generated bundled default. Per-run `GPU_CONTROL_*`
  values remain a separate workload input class, not hosted deployment
  settings.
- **Deployment manifests and hosted resources:** `.openai/hosting.json` now
  owns and validates the Sites project/binding aliases and MCP capability.
  Modal Secret names and attachments are source-inventoried in code. Checked-in
  CI-only workflow values and scopes are source-inventoried under A313.
  Hosted D1/R2 resource IDs, Sites environment revisions, GitHub effective
  token grants, and Modal Secret values/resources remain external state; no
  Wrangler config is part of the supported Sites path.

The unused legacy `gateway/.env.example` mixed the API-only PostgreSQL/OIDC
configuration with worker provider switches and workload settings. No current
Compose file, deployment unit, or operator runbook consumed it; the supported
legacy Gateway examples are the process-specific files under `gateway/deploy/`.
The duplicate was removed, and `gateway/tests/test_deploy_units.py` rejects its
reintroduction. This removes one stale template only; it does not complete the
Gateway and Modal runtime setting inventories or hosted Sites/Modal deployment
state; checked-in Sites manifest and CI source settings are covered above.
The local `gateway/docker-compose.yml` keeps the common API, migration, worker,
and supervisor settings in one Compose extension anchor; artifact storage is
added only to processes that mount the artifact volume. The Compose deployment
contract checks the expanded values and this process-specific exception.

Do not mark A11 complete until each of these runtime stages has a verified
owner/default/validation/consumer record and any contradictory or orphaned
settings have been resolved.
