# Runtime configuration ownership

**Status:** incremental inventory; executable guards cover Sites Worker
settings, Project Checks host environment reads, statically named Modal Python
environment reads, approved computed-key profile projections, and legacy
Gateway parser ownership.
Deployment-resource declarations remain separate inventory work.

## Scope and evidence

`sites/gpu-control-sites/scripts/check-worker-architecture.mjs` contains the
executable owner map for the 57 statically named Sites Worker settings. The
guard scans reachable Worker modules for dot access, optional chaining,
literal bracket access, and direct destructuring. A newly introduced setting
must be assigned an owner, and existing settings cannot be read outside that
owner. Two account-evidence setting names are deliberately accessed through a
computed key so one parser can serve the T4 and MAP L4 lanes; their frozen
allowlist is exported by `modal_account_evidence.js`, which is the only module
allowed to read computed Worker environment keys. The guard is included in
`npm test`. It compares the setting names in this document's Sites Worker
table with the static owner map and dynamic account-evidence allowlist, and
requires each row to cite every direct reader that owns its settings. Additional
composition/consumer modules may appear in the row without becoming setting
owners.

This inventory records names and ownership only. It never records values,
credentials, account evidence, or generated secret material. Missing optional
provider settings make their route unavailable; admission gates require the
literal string `true` and therefore fail closed when absent or malformed.
The Modal Python `SETTING_OWNERS` registry in
`modal/test_configuration_ownership.py` is the test-time authority for every
statically named runtime environment read: deployment profiles, credentials,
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
child-process dictionary. It does not claim data-flow coverage for arbitrary
copies of the environment. A separate AST guard confines dynamic reads through
the `environ` parameter to the MAP and owner-selected profile projection and
parsing functions. Their output key sets are checked against `SETTING_OWNERS`
and exact profile tests; adding a dynamic environment reader requires changing
the explicit owner map and its tests.
The MAP profile and security settings belong to
`modal/map_training_configuration.py`; owner-selected profile settings belong
to `modal/custom_training_plan.py`. `MAP_IMAGE_SOURCE_SHA` remains a distinct
build-time image identity: `workloads/map-training/Dockerfile` embeds it from
the immutable build argument, and `modal/map_training_configuration.py` owns
its canonical parsing before `modal/map_training_app.py` compares it with the
authorized plan source. It is not a deployment-time setting.

The environment passed to Modal's `provider_adapter_api` is composed from
`map_training_adapter_environment()` and
`owner_training_adapter_environment()`. Each profile owner defines its own
projection keys; `provider_adapter.py` no longer maintains a second combined
literal key list. The owner test checks each projection against the exact
reader inventory and confirms that the adapter function uses both owners.
Modal Secret attachments remain a separate credential mechanism.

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

## Modal provider credential boundaries

The credential inventory below records distinct consumers without recording
credential values. Secret values were not read during this source review.

| Setting or secret boundary | Read/validation owner | Consumer and boundary |
| --- | --- | --- |
| `PROVIDER_ADAPTER_KEY_ID`, `PROVIDER_ADAPTER_HMAC_KEY_B64` | `provider_adapter_auth.authenticate_delegation()` reads the adapter-auth Secret and validates the identifier, base64, and decoded key length. | `provider_adapter._verify()` delegates each signed Sites request to this module for canonical envelope/HMAC verification and atomic nonce claim. These keys authorize the Sites-to-Modal adapter envelope and are separate from provider credentials. |
| `KAGGLE_API_TOKEN` | `_service()` reads it to decide whether the Kaggle route is configured; `ProviderSettings.validate()` checks token shape. | `provider_runtime.kaggle_backend._default_runner()` intentionally reads it again at subprocess launch and passes only this token plus an explicit basic environment allowlist. The launch-time read is a credential projection boundary, not a second provider-selection policy. |
| `HF_SPACE_READ_TOKEN`, `HF_ARTIFACT_WRITE_TOKEN` | `_service()` constructs `ProviderSettings`; that object validates token shape and distinctness. | The Hugging Face Space reader and artifact writer consume separate token fields and fixed resource allowlists. |
| `RUNPOD_API_KEY` | `provider_adapter._runpod_key()` reads and validates the RunPod Secret at each fixed relay operation. | `runpod_relay.relay()` receives one bearer value for the pinned RunPod API origin and fixed route. |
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

## Provider-runtime workload environments

These values live inside the external provider workload or Space. They do not
share the Modal adapter's deployment environment merely because their names
refer to the same provider.

| Runtime boundary | Setting | Owner and source | Consumer and meaning |
| --- | --- | --- | --- |
| Owner-selected dependency wheel download | `PATH`, `HOME`, `PIP_CONFIG_FILE`, `PIP_NO_INPUT`, `PIP_DISABLE_PIP_VERSION_CHECK`, `PIP_NO_CACHE_DIR`, `PYTHONNOUSERSITE`, `LC_ALL` | Exact dictionary in `custom_training_dependencies.download_locked_wheels()`; `PATH` is fixed to `/usr/local/bin:/usr/bin:/bin`, and no ambient process environment is copied. | `pip download` retrieves only hash-pinned binary wheels; `test_custom_training_dependencies.py` asserts the complete environment and rejects ambient `PATH`/credential inheritance. |
| Kaggle submission subprocess | `KAGGLE_API_TOKEN` | Modal `provider_runtime/kaggle_backend._default_runner()` projects the credential after `ProviderSettings` validation. | Kaggle CLI authenticates the submitted notebook/kernel. The subprocess receives only this credential and its explicit basic environment allowlist. |
| Kaggle submission subprocess | `PATH`, `TMPDIR`, `LANG`, `LC_ALL`, `TZ`, `SSL_CERT_FILE`, `SSL_CERT_DIR`, `REQUESTS_CA_BUNDLE`, `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY`, and lowercase proxy equivalents | `KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS` in `provider_runtime/kaggle_backend.py` | `_default_runner()` forwards only present allowlisted process settings, then adds the Kaggle token and a fresh temporary `HOME`. The provider-runtime CI suite adjacent to the canonical implementation checks the complete child environment key set and credential exclusions. |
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
| Modal provider adapter | Secrets `gpu-control-worker` and `gpu-control-provider-adapter-auth` | `provider_adapter.py` attaches both to `provider_submit_worker` and `provider_adapter_api`; the first supplies provider credentials, the second the adapter request-signing key and key ID. | Whether these named Secrets exist or which values they contain. |
| Modal provider adapter | App `gpu-control-provider-adapter`; Volumes `gpu-control-provider-adapter-data`, `gpu-control-owner-training-source`, `gpu-control-owner-training-checkpoints` | `custom_training_plan.py` owns the provider resource ID; `provider_adapter.py` derives the App name. All three Volumes use `create_if_missing=True`; `/data` is mounted by both functions, and `/source-store` plus `/checkpoint-store` only by `provider_adapter_api`. | Whether the named App or Volumes exist, their contents, lifecycle/retention settings, or account binding. |
| Modal RunPod relay | RunPod Serverless endpoint `wwlos460xbfw5q` | `workloads/registry.json` owns `runpod_canary.provider_resource_id`; the generated Modal registry supplies the relay endpoint, and Sites rejects relay-mode configuration when its endpoint differs. Repository-state exceptions repeat the ID as governance constraints and tests require equality. | Whether the named endpoint exists, its live image/configuration, or current credential scope. |
| Modal provider adapter | Dicts `gpu-control-provider-adapter-nonces`, `gpu-control-provider-adapter-submissions` | Both use `create_if_missing=True`; the nonce Dict backs signed-request replay claims and the submission Dict backs idempotent provider dispatch/recovery. | Current records, availability, or retention configuration. |
| Modal GPU canary | `gpu-control-modal-gpu-canary/run_canary` | `workload_registry.py` owns the registered provider resource ID; `modal_gpu_backend.py` derives its function lookup from it. A source contract verifies the ID against the function declared in `gpu_canary.py`, whose isolated deployment image does not import the control-plane registry. | Whether the named app or function is currently deployed in Modal. |
| Modal MAP app | App `gpu-control-map-training`; functions `train_map`, `read_map_checkpoint`; volumes `gpu-control-map-corpus`, `gpu-control-map-checkpoints` | `map_training_configuration.py` owns the app/function identities, derived training provider resource ID, and both corpus/checkpoint Volume names. The app definitions and backend lookups consume that authority. Both Volumes use `create_if_missing=False`; corpus mounts read-only and checkpoints read/write. | Whether the named app, functions or volumes exist in Modal, or whether the volumes contain data. |
| GitHub Actions image publishing | Workflow-scoped `GITHUB_TOKEN` | `publish-map-training.yml` and `publish-runpod-canary.yml` use the generated token to authenticate to GHCR only in main-branch image-publish jobs; the pull-request RunPod job builds without publishing. | Repository/org policy and actual token grants at run time. |
| ChatGPT Sites deployment | Platform bindings `DB`, `BUCKET` | The Site README and Worker use D1/R2 binding names, but this checkout has no Wrangler deployment manifest declaring them. | Hosted binding IDs, secret values, environment revisions, or deployment state. |

The table intentionally separates repository declarations from platform
configuration. An absent manifest means this inventory cannot mechanically
prove hosted bindings or secret provisioning; those require a read-only
platform-state audit rather than inference from names in source.

## CI-only environment and token scope

These values belong to GitHub Actions jobs, individual steps, or a disposable
CI container. They are not Sites deployment settings and do not prove any
provider credential is present. The workflow files are their authority; the
root workflow-security test compares declared environment names with this
table. Values that look credential-like in the Gateway database job are fixed
local test fixtures.

| Workflow / scope | Values or credential | Owner and purpose |
| --- | --- | --- |
| `dry-run.yml` / `validate` job | `TARGET_REPO`, `TARGET_SHA`, `DOCKERFILE_PATH`, `GPU_PROFILE`, `MAX_RUNTIME_MINUTES`, `MAX_COST_USD` | Explicit workflow-dispatch inputs consumed by source and request validation. The job runs only on `main` and creates no GPU resource. |
| `dry-run.yml` / source-verification step | Built-in `GITHUB_TOKEN` from `github.token` | Passed only to exact public-source verification for GitHub API rate limits; it is not available to earlier steps or at job scope. |
| `ci.yml` / Sites Worker job | `MIGRATION_BASE_SHA` | Trigger-derived comparison base for append-only D1 migration validation. |
| `ci.yml` / reference-container step | `GPU_CONTROL_SECRET_SENTINEL` | Non-secret host-only test sentinel used to prove ambient values are not inherited by the isolated reference workload. |
| `gateway-ci.yml` / provider and API test steps | `PYTHONPATH` | Adds the repository-owned Gateway, Modal adapter, and core packages to the test import path for those steps only. |
| `gateway-ci.yml` / PostgreSQL job and service | `GATEWAY_TEST_DATABASE_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Local ephemeral PostgreSQL contract-test service. The literal credentials in this workflow are test-only and do not configure a hosted database. |
| `project-checks.yml` / cleanup step | `RUN_ID` | GitHub run ID, used only to derive the disposable project-test container name during cleanup. |
| `project-checks.yml` / report step | Built-in `GITHUB_TOKEN` from `github.token` | Passed only to the sanitized issue-report publisher; the job declares `issues: write`, and checkout credentials are not persisted. |
| `publish-map-training.yml` / image job | `MAP_SOURCE_REVISION`, `MAP_PYTHON_BASE` | Immutable workload source revision and Python base-image digest used to build and label the MAP image. The job is main-only and declares `packages: write`. |
| `publish-map-training.yml` / isolated image-check container | `EXPECTED_MAP_SHA` | Passed with `docker run -e` from `MAP_SOURCE_REVISION` while the container runs with `--network none`; the image's baked source SHA must match the expected immutable revision. |
| `publish-map-training.yml`, `publish-runpod-canary.yml` / image publish steps | Built-in `secrets.GITHUB_TOKEN` | Docker login to GHCR in the main-only publication jobs. The RunPod pull-request build has `push: false` and no package-write permission. |
| `publish-runpod-canary.yml` / build jobs | `SOURCE_REVISION` | Pull-request head SHA for the non-publishing build, or `github.sha` in the main-only publication job; passed as the image's immutable source identity. |

## Project Checks runner environment

These are GitHub Actions-provided host values read directly by
`project_control/runner.py`; the workflow does not declare them as custom
settings. `main()` first reads and bounds the event JSON from
`GITHUB_EVENT_PATH`; `validate_event()` then checks identity and run context
before source retrieval or execution. `PATH` is retained only to locate host
subprocesses; the isolated workload container receives its own fixed
environment. The report never publishes these raw values.

| Runtime owner | GitHub-provided environment values | Purpose and validation |
| --- | --- | --- |
| `project_control/runner.py` | `GITHUB_EVENT_NAME`, `GITHUB_REPOSITORY`, `GITHUB_REF`, `GITHUB_RUN_ATTEMPT`, `GITHUB_ACTOR_ID`, `GITHUB_SHA`, `GITHUB_RUN_ID`, `GITHUB_EVENT_PATH`, `RUNNER_TEMP`, `PATH`, `GITHUB_TOKEN` | `validate_event()` pins event, repository, main ref, first attempt, owner actor, commit SHA and run-ID syntax; `main()` reads the bounded event file and derives a run-scoped temp path. `GITHUB_TOKEN` is used only for fixed GitHub API operations in the isolated report step. `clean_environment()` forwards only host `PATH` and fixes `HOME`/`LANG`. |

## CI token permission scopes

This table records each explicit GitHub Actions `permissions` mapping at its
workflow or job boundary. The workflow-security tests compare it with the
parsed workflow files and reject implicit or unsupported permission scopes.
The environment/token table above remains a separate inventory because a
credential's presence and the token's granted authority are different facts.

| Workflow | Scope | Permission | Access | Purpose |
| --- | --- | --- | --- | --- |
| `ci.yml` | `workflow` | `contents` | `read` | Checkout and source validation. |
| `dry-run.yml` | `workflow` | `contents` | `read` | Checkout and immutable public-source verification. |
| `gateway-ci.yml` | `workflow` | `contents` | `read` | Checkout and Gateway contract tests. |
| `project-checks-ci.yml` | `workflow` | `contents` | `read` | Checkout and project bridge tests. |
| `project-checks.yml` | `workflow` | `contents` | `read` | Default read-only workflow token. |
| `project-checks.yml` | `job:execute` | `contents` | `read` | Checkout for the isolated project test. |
| `project-checks.yml` | `job:report` | `contents` | `read` | Checkout and sanitized report preparation. |
| `project-checks.yml` | `job:report` | `issues` | `write` | Publish the sanitized project-test issue report. |
| `publish-map-training.yml` | `workflow` | `contents` | `read` | Default read-only workflow token. |
| `publish-map-training.yml` | `job:publish` | `contents` | `read` | Checkout for the image build. |
| `publish-map-training.yml` | `job:publish` | `packages` | `write` | Publish the image to GHCR on main. |
| `publish-runpod-canary.yml` | `workflow` | `contents` | `read` | Default read-only workflow token. |
| `publish-runpod-canary.yml` | `job:publish` | `contents` | `read` | Pull-request image build without publishing. |
| `publish-runpod-canary.yml` | `job:publish-image` | `contents` | `read` | Checkout for the main image build. |
| `publish-runpod-canary.yml` | `job:publish-image` | `packages` | `write` | Publish the image to GHCR on main. |

No tracked Wrangler deployment manifest was found in this checkout. D1/R2
binding declarations and hosted environment values therefore remain platform
state to verify separately; CI fixtures cannot establish them.

`DB` and `BUCKET` are platform-injected resource capabilities, not scalar
configuration settings. D1 access remains distributed among domain modules;
R2 reads, writes, and deletes are owned by `run_artifacts.js` and separately
guarded. The current Worker scan does not claim to analyze aliased `env`
objects or dynamic property names.

## Sites Worker settings

| Domain | Binding names | Kind / provider / stage | Default and validation owner |
| --- | --- | --- | --- |
| ChatGPT owner boundary | `GPU_CONTROL_ALLOWED_USER_IDS` | Owner allowlist; Sites request authentication | Missing or unmatched identity denies access; `mcp_request_auth.js` parses and checks it. |
| GitHub App and repository access | `GITHUB_APP_ID`, `GITHUB_APP_SLUG`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET`, `GITHUB_APP_OAUTH_CALLBACK_URL`, `GITHUB_APP_TOKEN_ENCRYPTION_KEY` | GitHub App identity, OAuth, signing and token-encryption settings; Sites deployment | No usable fallback. `github_app_jwt.js` owns App ID/slug and signing-key parsing; `github_user_oauth.js` owns OAuth client/callback parsing; `github_user_token_vault.js` owns the 32-byte encryption-key check. `github_app_connection.js` composes those readiness results. Incomplete configuration disables connection. |
| Google Colab connection and admission | `GOOGLE_COLAB_OAUTH_CLIENT_ID`, `GOOGLE_COLAB_OAUTH_CLIENT_SECRET`, `GOOGLE_COLAB_OAUTH_CALLBACK_URL`, `GOOGLE_COLAB_TOKEN_ENCRYPTION_KEY`, `GOOGLE_COLAB_WORKLOAD_ADMISSION_ENABLED` | Google OAuth credentials and Colab admission; Sites deployment | OAuth settings are required for connection; `google_colab_connection.js` validates lengths, exact HTTPS callback, and encryption key. Admission is off unless `google_colab_policy.js` sees literal `true`. |
| Modal CPU profile and transport | `CPU_WORKLOAD_ADMISSION_ENABLED`, `CPU_WORKLOAD_REPOSITORY`, `CPU_WORKLOAD_SOURCE_SHA`, `CPU_WORKLOAD_IMAGE_DIGEST`, `MODAL_WORKLOAD_IMAGE_FINGERPRINT`, `MODAL_API_URL`, `MODAL_PROXY_TOKEN_ID`, `MODAL_PROXY_TOKEN_SECRET` | Fixed CPU workload profile and authenticated Modal control API; Sites deployment | Admission is off unless `modal_cpu_policy.js` sees literal `true`. `modal_cpu_configuration.js` validates repository/source/image identity; `modal_http_client.js` requires the pinned HTTPS origin and well-formed proxy token identifiers. Missing configuration reports unavailable. |
| Modal GPU account evidence and admission | `MODAL_GPU_WORKLOAD_ADMISSION_ENABLED`, `MODAL_GPU_ACCOUNT_EVIDENCE_JSON` | GPU admission gate and short-lived operator-observed Modal account evidence; Sites deployment | Admission is off unless `modal_gpu_policy.js` sees literal `true`. The fixed T4 evidence key is allowlisted by `modal_account_evidence.js`, which rejects absent, expired, mismatched, oversized, or malformed evidence; no evidence means unavailable. |
| MAP fixed training profile and account evidence | `MAP_TRAINING_ADMISSION_ENABLED`, `MAP_TRAINING_SOURCE_SHA`, `MAP_TRAINING_MODAL_IMAGE_ID`, `MAP_TRAINING_IMAGE_DIGEST`, `MAP_TRAINING_HOURLY_MICROUSD`, `MAP_TRAINING_QUOTE_EXPIRES_AT`, `MAP_TRAINING_RUNTIME_SECONDS`, `MAP_TRAINING_MONTHLY_MICROUSD`, `MAP_TRAINING_CONTROL_PLANE_SHA`, `MAP_TRAINING_ACCOUNT_EVIDENCE_JSON` | Fixed MAP source/image/rate/runtime, admission, authorization identity, and short-lived Modal L4 evidence; Sites deployment | Admission requires literal `true`. `map_training_configuration.js` owns profile parsing, `training_security_configuration.js` owns the immutable control-plane identity, and `modal_account_evidence.js` owns the allowlisted computed evidence read. Plan and submission boundaries reject invalid or mismatched profile data. |
| Owner-selected training profile | `OWNER_TRAINING_RUNTIME_IMAGE_ID`, `OWNER_TRAINING_HOURLY_MICROUSD`, `OWNER_TRAINING_STAGING_HOURLY_MICROUSD`, `OWNER_TRAINING_QUOTE_EXPIRES_AT`, `OWNER_TRAINING_MAX_RUNTIME_SECONDS`, `OWNER_TRAINING_MAX_COST_MICROUSD`, `OWNER_TRAINING_MONTHLY_MICROUSD`, `OWNER_TRAINING_ADMISSION_ENABLED` | Modal owner-selected training image, price, budget, runtime and admission; Sites deployment | No profile fallback; `training_runtime_profile.js` is the only binding reader. Admission requires literal `true`; capability and exact-plan validation enforce numeric bounds and quote expiry. |
| Modal provider-adapter transport | `PROVIDER_ADAPTER_URL`, `PROVIDER_ADAPTER_HMAC_KEY_B64`, `PROVIDER_ADAPTER_KEY_ID`, `PROVIDER_ADAPTER_PROXY_TOKEN_ID`, `PROVIDER_ADAPTER_PROXY_TOKEN_SECRET` | Fixed authenticated Sites-to-Modal adapter transport; Sites deployment | No default credentials; `provider_adapter_client.js` pins the adapter host and validates key/token formats and HMAC key length. Invalid or incomplete configuration makes the adapter unavailable. |
| RunPod profile and transport selection | `RUNPOD_API_KEY`, `RUNPOD_WORKLOAD_IMAGE`, `RUNPOD_SERVERLESS_ENDPOINT_ID`, `RUNPOD_GPU_ID`, `RUNPOD_SERVERLESS_HOURLY_PRICE_USD`, `RUNPOD_SERVERLESS_GPU_POOL_ID`, `RUNPOD_WORKLOAD_SOURCE_SHA`, `RUNPOD_USE_PROVIDER_ADAPTER` | RunPod fixed workload profile and direct-versus-relay selection; Sites deployment | `runpod_configuration.js` validates immutable image/source, endpoint, GPU, pool, price ceiling and credential/relay selection. In relay mode, the configured endpoint must equal the registered canary workload's `provider_resource_id`. Missing, malformed, or mismatched values do not produce a usable profile. |
| RunPod admission and account state | `RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED`, `RUNPOD_WORKLOAD_ADMISSION_ENABLED`, `RUNPOD_ACCOUNT_SCOPE_ID`, `RUNPOD_ACCOUNT_SCOPE_HMAC_KEY_B64`, `RUNPOD_STATE_KEY_B64` | RunPod admission, provider-account lease identity, and encrypted completion-key state; Sites deployment | Admission requires literal `true` for both transport verification and workload gate in `runpod_admission.js`. `runpod_lifecycle.js` consumes account-scope and state keys; downstream cryptographic operations reject malformed key material. |

All rows above are deployment-time Sites settings. Per-run plan fields are not
deployment settings: they are validated against their immutable plan and
projected into a bounded workload environment by the execution path.

## Remaining inventory work

- **Modal Python adapter:** every statically named environment read is guarded
  by the `SETTING_OWNERS` registry. MAP and owner-selected adapter profile
  projections now come from their domain owners, and computed reads through
  the `environ` parameter are confined to those profile owner functions.
  Adapter HMAC key reads and signed-envelope/replay validation belong to
  `provider_adapter_auth.py`; the owner-selected wheel-download subprocess now
  receives a fixed exact environment. A packaging contract checks provider
  adapter Secret/Volume/Dict identities, creation flags, function attachments,
  and their appearance in this inventory. Remaining deployment work is a
  read-only hosted-resource audit and any required lifecycle/retention policy;
  never infer hosted credential state from source names.
- **Legacy Gateway:** `Settings.from_env()` in `gateway/gpu_gateway/config.py`
  is the single parser for its deployment settings. `workload_registry.py`
  owns the immutable workload model, `WorkloadRegistrySource`, and registry
  settings; the worker consumes one captured source for readiness and exact
  registry match. An AST
  contract derives the parser's setting names and requires direct environment
  reads for those names to remain in `config.py`; a separate ownership contract
  pins the registry inputs to `workload_registry.py`. The scanner covers
  `os.getenv`, `os.environ.get`, aliases of `os.environ`, and literal
  `os.environ[...]` access. A separate AST contract requires
  `GATEWAY_LOCAL_CPU_POLICY_FILE` to be read only by `admission.py`, which owns
  resolving the operator policy path and its default. `PATH`, `HOME`, and
  `LANG` are child-process environment controls owned by the local backend;
  these runtime inputs are not deployment settings parsed by
  `Settings.from_env()`. This service is not the Sites runtime, and its
  retirement remains an open external-consumer decision. The `Settings` model
  also owns the four trust-domain key-ID grammars and configuration fields.
  `trusted_ed25519_keyring.py` owns their shared bounded JSON/PEM/Ed25519
  public-key parsing; `ed25519_private_key.py` owns private-key PEM parsing
  and Ed25519 type checks for configured and worker-signing keys. The owner
  tests keep policy-specific patterns and errors at their callers and reject
  duplicate production parsers. These owners do not combine distinct key
  purposes or signature verification.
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
- **Hosted configuration state:** source-level ownership for the Sites,
  Modal, and CI configuration is inventoried above. Verify deployed Wrangler
  bindings, Modal resources, configured secrets, values, and lifecycle policy
  through a read-only platform audit; never infer hosted state from names or
  CI fixtures.

Do not mark A11 complete until each of these runtime stages has a verified
owner/default/validation/consumer record and any contradictory or orphaned
settings have been resolved.
