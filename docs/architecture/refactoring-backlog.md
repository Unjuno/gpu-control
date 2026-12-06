# Architecture and product-fitness backlog

**Owner:** repository maintainers  
**Last refreshed:** 2026-12-06
**Scope:** make an ordinary ChatGPT request reliably run an authorized
owner-selected experiment on a compatible external compute provider, then
return verified results, while reducing architectural ambiguity.

This backlog is a task pool, not authorization to enable paid compute, change
provider accounts, deploy production, or remove externally used interfaces.
Current mode is `parked` in `policies/repository-state.yaml`.
Historical task briefs are preserved in the [archive](archive/refactoring-task-briefs.md);
completed-batch evidence remains in the append-only [progress log](refactoring-progress.md).

The agent-facing MCP surface is intended to work from ordinary ChatGPT/Work
and compatible external MCP clients. This is a product requirement, not proof
that every client has been connected or that the source candidate is deployed.
Keep client compatibility, owner authentication, run discovery,
budget/admission boundaries, and lifecycle evidence explicit in release
acceptance.

## Ordering principles

1. Establish true source/release status before refactoring.
2. Close the end-to-end user path and security contract before optimizing
   internal abstractions.
3. Give each core concept one authority; generate cross-runtime copies where
   practical instead of maintaining behavior by hand.
4. Migrate callers, retain only required compatibility, then delete old code.
5. Keep every batch small, independently reviewable, reversible and green.

## Active reconciliation

There are no open A389/A390 reconciliation tasks. The former Gateway recovery
normalization is integrated as A468; training observation persistence and
training lifecycle projection are integrated as A468/A474/A475. Historical
Modal cleanup uncertainty remains tracked separately under A326. Do not reuse
the historical A389/A390 identifiers for new work.

## Agent/client ergonomics

- Make a fresh compatible ChatGPT/Work or external MCP client able to discover
  provider/workload choices, select an authorized source, carry internal IDs,
  and follow the same authenticated lifecycle without manual run-ID invention.
- Define compatibility by the actual connection contract in
  [`MCP_CLIENTS.md`](../../sites/gpu-control-sites/MCP_CLIENTS.md): remote
  Streamable HTTP, OAuth authorization code with PKCE S256, protected-resource
  and authorization-server metadata, and public-client registration. A client
  that lacks these capabilities needs native MCP/OAuth support; credentials
  must not be pasted into prompts or substituted with provider keys.
- Treat plain-language intent as the product interface. Tool schemas and
  descriptions should lead the agent through capability discovery, bounded
  prepare, one exact execution confirmation at the client boundary, submit,
  polling, result/artifact retrieval, and cleanup verification.
- Keep provider additions behind the common lifecycle contract. A provider is
  not usable merely because it has an OAuth connection, health route, or
  separate MCP server; its budget, ownership, idempotency, results, and cleanup
  must be visible in the same agent flow.
- Validate these requirements with scenario-driven tool-contract tests and
  real client acceptance before advertising a route. Source checks do not prove
  that an ordinary chat has the integration enabled or deployed.

## Active follow-ups

- **A455 — Complete owner-bound GitHub source access (open, release gated):** after the reviewed candidate is released, complete the GPU Control owner OAuth callback and verify repository listing through the product MCP. GitHub App installation scope, browser sign-in, and the owner-bound GPU Control link are separate facts. The start response's `repository_selection` must match the owner's requested scope; never direct an owner who requested all repositories into a selected-only flow. Read access alone does not authorize code execution. See [Project status](../STATUS.md) and A1.

- **A324 — Prove the Sites identity-header boundary (open, security):** establish whether the hosted Sites edge strips or overwrites a client-supplied `oai-authenticated-user-id`; otherwise verify an authenticated non-owner is rejected. Keep owner-only acceptance open until that boundary is evidenced. See A0 and [Project status](../STATUS.md).

- **A326 — Reconcile existing Modal training state and cleanup (open, operational evidence):** source-level `training_list`, `training_status`, and idempotent `training_prepare` now share `projectTrainingRun` (A702). Still resolve the reported live-run disagreement using the existing run identities and establish provider terminal state plus cleanup; D1 projections alone do not prove provider cleanup. See A3 and [Project status](../STATUS.md).

## P0 — release truth and runnable ChatGPT path

### A0. Reconcile branch, review, deployment and provider acceptance

- **Evidence:** owner-selected Modal source paths are present
  in the repository. Source, merge, review, CI, migration, deployment,
  configuration and end-to-end acceptance are separate facts. Their changing
  current values belong only in [Project status](../STATUS.md); the activation
  gate belongs to `policies/repository-state.yaml`.
- **Work:** keep one compact release record in Project status and refresh its
  external facts from GitHub, Sites and provider accounts before release
  decisions. Do not copy transient PR heads, check results or live settings
  into architecture task descriptions.
- **Current agent-first invariant:** a user describes the experiment in a
  compatible MCP client; the agent resolves authorized source and compatible
  external GPU, carries IDs/provider details internally, and returns verified
  result and cleanup. ChatGPT chat/Work is an important client, not a product
  boundary. The selected external providers are Modal, Kaggle, Hugging Face
  Hub/ZeroGPU, and RunPod. Colab is retired and must not be offered or receive
  new execution requests; owner-scoped reads of historical runs/artifacts
  remain available. Neither source status nor local tests prove deployed
  readiness or a live run. Fixed-workload support does not imply arbitrary
  repository execution.
- **Done when:** no current-state document promotes PR source or old canaries
  into present-day deployed capability; the first-run ChatGPT prompt names
  actual available actions and blockers.

### A1. Make the owner-selected experiment a complete conversational journey

- **Evidence:** source modules exist for GitHub App selection, registration,
  default-branch pinning, manifest/lock inspection, plan, staging, isolated
  custom Modal Sandbox, outputs and cleanup. `experiment_capabilities`
  exposes owner-selected readiness separately from fixed workloads.
  `OWNER_TRAINING_ADMISSION_ENABLED` is independently gated; policy is parked.
- **Security correction merged via PR #70:** the GitHub Setup URL installation ID no
  longer binds directly to a Sites owner. A one-time GitHub user OAuth+PKCE
  flow proves access to the exact installation before binding. Forward
  migration 0033 invalidates older, unverified bindings. Modal CPU/memory hard
  limits, workload-readable staged wheels, manifest-Python wheel resolution,
  and the delegated artifact route are also enforced in source.
- **Account-budget boundary:** MAP L4 plans require a
  short-lived operator-observed Modal Workspace usage/price record for the
  `$1.00` account limit. The record is bound into the approved plan, displayed
  on its confirmation page, checked before dispatch, and constrained by a
  hard `$1.00` Sites monthly maximum. It is not a signed live billing API
  attestation. Account-side limit evidence and current release readiness are
  tracked in [Project status](../STATUS.md).
- **Remaining:** verify current release blockers in
  [Project status](../STATUS.md) before acting; this task pool does not assert
  that account settings, provider admission, deployment, or cross-account
  isolation are currently ready. Product acceptance still requires an actual
  compatible-client lifecycle through result retrieval and cleanup. Current PR
  heads, CI, deployment and live account state remain only in Project status.
  Source/tests do not close product acceptance.
- **Work:** from a request such as “try training this repository,” resolve the
  named repository from the coverage of the owner's connected GitHub App
  installations and current linked-user access. An **All repositories**
  installation makes every current and future repository in that account or
  organization eligible for this source check without selecting each
  repository during installation; GitHub's **Only select repositories** option
  remains narrower. Then pin the current default commit, inspect the contract,
  and select only a currently compatible and admitted external GPU route. The
  agent generates and carries internal registration/run IDs; it never asks
  the user to find or provide them. It previews bounded defaults, presents
  the exact destructive MCP confirmation once, submits idempotently, polls
  the same run, retrieves bounded metrics/artifacts, and verifies cleanup.
  Ask only for a missing product choice such as repository when the request is
  ambiguous. Keep missing capability explicit; never silently fall back to a
  different or paid provider.
- **Product requirement:** the user can make an ordinary-language request in
  ChatGPT/Work or another authenticated compatible MCP client, such as “try
  this experiment.” The agent discovers the owner-selected repository and
  current executable routes, carries all internal IDs, and chooses a
  compatible external GPU without requiring a separate CLI or a pre-registered
  workload. Every client uses the same owner, plan, budget, run, artifact, and
  cleanup contract. A local/container-only result does not satisfy this
  requirement.
- **Client quickstart (2026-11-29):**
  [`MCP_CLIENTS.md`](../../sites/gpu-control-sites/MCP_CLIENTS.md) now includes
  a copyable owner-selected repository prompt and a read-only capability
  prompt. It directs the agent to keep IDs internal, prefer an actually
  available free route, avoid paid fallback, verify result/artifact/cleanup,
  and stop for missing owner decisions. It explicitly defers to the current
  MCP release rather than presenting PR source as deployed capability.
- **Provider sequence:** Modal GPU is the first owner-selected implementation.
  Colab is retired from the GPU Control product route. Do not restore its
  hosted MCP adapter, CLI adapter, OAuth connection, or provider sequence.
  Preserve historical run/artifact reads without contacting Google. The
  selected four-provider scope and live release facts are tracked separately
  in [Project status](../STATUS.md). Kaggle and Hugging Face fixed-workload
  routes do not imply arbitrary-repository support.
- **RunPod implementation constraint (2026-11-28):** its fixed Serverless
  endpoint executes a deployed custom worker image; queue endpoints document
  retry-on-failure behavior. The per-job policy exposes execution timeout and
  TTL, but available documentation does not establish that arbitrary source
  can run with Modal's separate staging/GPU-Sandbox boundary, no-egress rule,
  or one-attempt billing bound. Do not retrofit the fixed canary. First prove
  per-job isolation, worker-reuse cleanup, retry accounting, durable artifact
  capture, and current endpoint semantics under [ADR 0008](decisions/0008-runpod-owner-selected-execution.md).
  If those guarantees cannot be shown, RunPod must not advertise the
  owner-selected route.
- **Done when:** ChatGPT/Work and compatible remote MCP clients expose the same
  owner-selected path through the common MCP contract; the agent resolves
  repository and commit without asking
  for internal IDs; compatible, authorized external GPU routes are selected
  from current capability evidence; and current acceptance proves plan through
  result retrieval and cleanup for each advertised owner-selected provider.
  No release claim based solely on unit tests, a plan, a staging sandbox, or an
  old run.

### A2. Resolve release gates without confusing them with user approval loops

- **Evidence:** user intent should survive prepare/status calls; native MCP
  confirmation of a destructive write is a client boundary. Repository policy
  separately requires exact-head CI, independent security review, and live
  activation gates.
- **Work:** document the distinct actors and each gate. Remove duplicate
  conversational questions for an already explicit run request; retain native
  write confirmation and hard review/security requirements.
- **Done when:** agent never asks the user to repeat the same run request, and
  never presents repository approval, security review, provider admission, or
  client write confirmation as interchangeable.

## P1 — authority, state and provider boundaries

### A3. Enforce lifecycle authority across D1, adapter journal and provider

- **Evidence:** Sites D1 stores owner-visible plans and cleanup evidence;
  route-specific recovery records exist for RunPod account leases, Colab
  runtime operations, and Modal GPU admission; the Modal custom-training
  adapter also stores dispatch recovery in Modal Dict. Volumes stage source,
  checkpoints and artifacts.
- **Current ownership:** ADR 0002 defines D1 as product authority for owner,
  immutable plan, one-time reservation, authorization, budget and verified
  cleanup; provider-specific records as bounded operation/recovery state; and
  provider inspection as execution evidence. RunPod and Modal use different
  recovery identities and transitions; legacy Colab records are read-only and
  never contact Google. Missing or conflicting
  observations stay uncertain and never authorize a replacement allocation.
- **Work:** verify this rule across fixed Modal, RunPod, Kaggle, Hugging Face and
  owner-selected routes; define journal retention and recovery after adapter
  data loss. Keep secrets and raw large artifacts out of D1. The current
  `experiment_reconcile` is an explicit owner-authenticated MCP call, not a
  scheduled background worker; do not promise recovery after a chat closes.
  Owner-selected `training_*` runs also have no background reconciler. Decide
  and verify a durable background execution host before making unattended
  cleanup an advertised property.
- **Done when:** each route has one transition authority, cross-layer tests
  cover response loss, duplicate delivery, provider terminal mismatch and
  cleanup pending without duplicate allocation, and journal retention cannot
  strand a run or erase the only recovery evidence.
- **Historical source inventory (2026-11-28):** `provider_account_leases` and its
  event table fence RunPod account-scoped dispatch; `google_colab_run_operations`
  binds the Sites run to Colab runtime/session/execution recovery; the D1
  `modal_gpu_active_lease` coordinates the fixed Modal GPU lane; and Modal Dict
  fences custom-training Sandbox creation. This inventory documents distinct
  responsibilities; it does not yet prove every route's response-loss,
  terminal-state, cleanup, or durable-record-loss behavior.
- **Modal journal retention gap and mitigation (2026-11-28):** the custom-
  training `submission_store` is a Modal Dict. [Modal's current security
  guide](https://modal.com/docs/guide/security#data-privacy) says Dict entries
  expire after seven days without a read or write. The candidate now stores a
  bounded terminal result projection in D1 and passes the exact owner-bound D1
  plan on status, cancellation, checkpoint and artifact calls. If the Dict is
  absent, the adapter recovers only the deterministic Sandbox or the run-scoped
  Modal Volume's validated `result.json`; it never starts a replacement. A
  missing/contradictory plan, resource or receipt remains uncertain. This
  closes the sole-journal gap for this source path, but does not add a
  background reconciler. Modal Volumes persist until deleted and may incur
  storage charges ([Volumes guide](https://modal.com/docs/guide/volumes)); an
  explicit artifact retention/deletion policy remains open. This source change
  is not deployed or live-provider evidence.
- **Colab lifecycle evidence (2026-11-28):**
  `worker/google_colab_lifecycle.integration.test.js` exercises the real Sites
  lifecycle and migration with a SQLite-backed D1 adapter and a deterministic
  fake Colab MCP endpoint. It covers a lost `create_runtime` response,
  same-request-ID recovery, execution failure, and run-owned runtime deletion.
  A negative case rejects a non-empty delete response, preserves
  `cleanup_pending`, then recovers from an exact empty success response without
  replaying execution. Both normal status recovery and explicit cancellation
  use the same exact-empty deletion validator. Google's documented
  `delete_runtime` response is an empty protobuf message. This is source-level
  evidence only; it does not prove Google's live behavior, provider terminal
  mismatch, or live GPU execution. A submitted D1 plan whose Colab operation
  journal is missing now reports `uncertain` with provider allocation and
  cleanup unknown. Status, cancellation, and repeated submit fail closed
  without calling Colab or creating a replacement runtime. This prevents a
  false `prepared` result and duplicate allocation; it cannot reconstruct lost
  provider evidence, so manual reconciliation remains necessary.
- **Modal journal-loss audit (2026-11-28):** the fixed delegated Modal path
  retains `submit_attempted_at` in Sites D1, reconstructs only its deterministic
  provider handle, and never retries submit during status/cancel. If Modal Dict
  has lost the matching claim, the adapter rejects the handle; Sites returns
  `SUBMISSION_OUTCOME_UNCONFIRMED`. The existing integration test covers this
  missing-claim path. Owner-selected custom training has a separate D1
  dispatch claim: a repeated submit returns the saved local plan state, while
  status/cancel maps an adapter `not_found` to `uncertain`, so the route also
  fails closed. A new integration test verifies that missing custom-training
  adapter state reports provider allocation and cleanup as unknown, does not
  claim cancellation, and does not repeat submit.
- **RunPod cancellation evidence (2026-11-28):** a cancel request during an
  ambiguous submit is now persisted on the owner-bound D1 run. If the same
  provider receipt later becomes available, status synchronization cancels
  that job and confirms cleanup. Until then, `experiment_cancel` reports
  `pending`/`uncertain` instead of claiming completion. Missing account lease
  and provider-job recovery now surface as stable bounded MCP errors. This does
  not resolve lost account-lease records or prove the live relay contract.
- **RunPod terminal/lease recovery (2026-11-28):** terminal run state and
  cleanup receipt are written before the account lease's final transition. If
  that D1 write fails, status previously returned the confirmed terminal run
  while leaving some lease states unreleased. `resumeTerminalAccountLease`
  now resumes only the D1 lease transitions allowed by the exact saved cleanup
  receipt. SQLite-backed lifecycle tests inject failures after cancellation
  and ambiguous-submit TTL terminalization, then prove recovery releases the
  same lease without repeating provider cancellation or creating another job.
  Missing lease records and live provider behavior remain separate open cases.
- **Adapter operation error boundary (2026-12-01):** authenticated provider
  operations no longer map downstream `ValueError`, `PermissionError`, or
  `FileExistsError` to invalid delegation/replay responses. Those codes apply
  only while validating the signed request. Artifact and checkpoint failures
  use a bounded retrieval error, while logs retain the verified tool, a
  contract-allowlisted error code, and exception type. Provider-specific
  credential-expiry classification and live adapter behavior remain
  unverified. See ADR 0153 and the progress record.
- **A191:** a SQLite-backed lifecycle test now deletes the RunPod account lease
  while preserving the active D1 run and job ID. It verifies that status
  returns `RUNPOD_ACCOUNT_LEASE_MISSING`, makes no provider read or cleanup call,
  allocates no replacement job, and does not rewrite the run. Manual
  reconciliation after actual journal loss remains necessary.

### A4. Retire or isolate the legacy Gateway service without losing its real callers

- **Evidence:** the user-facing product boundary is Sites; `gateway/app.py`
  labels its FastAPI app a local compatibility entrypoint. The repository still
  contains the FastAPI/OAuth/SQLAlchemy/PostgreSQL API, worker, Compose and
  systemd deployment templates, plus their historical service tests. Current
  `gateway-ci.yml` selects separate Sites-owned provider-runtime, in-process
  Gateway API, and PostgreSQL contract groups; it does not run all Gateway
  integration, deployment, local-provider, or packaging modules. The exact
  routine/opt-in module ownership is recorded in the dated inventory below and
  should be reviewed by contract.
  `.github/workflows/project-checks-ci.yml` uses only `project_control/`.
  The retired comment-to-Gateway bridge had no active workflow and its disabled
  CLI, FastAPI routes, policy and tests have now been removed. These source
  facts do not prove that nobody outside this repository uses the legacy
  package or deployment files.
- **CI module inventory refreshed (2026-12-05):** the three routine manifests
  select 105 of 110 top-level `test_*.py` modules (14 provider-runtime, 83 API,
  and 8 PostgreSQL modules); the remaining five are explicitly opt-in in
  `gateway/tests/ci/opt-in.txt`. The test-module contract verifies that every
  top-level test module is assigned exactly once to routine CI or to an
  opt-in reason. This replaces the stale 57-of-82 snapshot. Nested helper
  modules are not test modules and are not included in this count.
- **Caller inventory refreshed (2026-12-05):** in-repository consumers are
  concrete, even though no production Gateway dependency is intended:
  `gateway-ci.yml` installs and runs provider-runtime compatibility, in-process
  Gateway API, packaging, deployment-unit, and PostgreSQL contract suites;
  `gateway/Dockerfile` and `gateway/Dockerfile.worker` build API/worker images;
  `gateway/docker-compose.yml` and `gateway/deploy/*.service` expose local or
  host-level launch contracts; `gateway/modal_worker.py` defines an optional
  scheduled Modal worker; and Python package-boundary/provider tests import
  `gpu_gateway` and enforce its namespace. These are source-level callers and
  contracts, not proof of currently deployed resources. Modal workspace state,
  external clones, and operators outside this repository were not inspected.
  Therefore removing the Gateway package, deployment files, or Modal worker
  would be a breaking product/operations decision, not a dead-code cleanup.
- **Decision:** do not treat Gateway as a production deployment. Keep its two
  remaining concerns separate: provider-runtime compatibility imports and
  legacy Gateway service code. The Sites transport is named
  `provider_adapter_client.js` because it calls the authenticated Modal provider
  adapter. Historical D1 table names and `GATEWAY_DELEGATION_*` error codes are
  retained for compatibility; they do not imply a runtime dependency on the
  legacy Gateway service.
 each retained module has a
  caller or an explicit archival reason.

### A5. Keep provider metadata, runtime capability and budget separate in one read model — implemented at source

- **Status:** architecture boundary and existing enforcement audited at A145;
  runtime code was already in place before this documentation batch.

- **Evidence:** `workloads/provider-catalog.json` is the authority for the
  Sites product's stable provider/route metadata and generates
  `worker/provider_catalog.js`. `scripts/generate_workload_registry.mjs`
  validates provider references, billing classifications, and workload-to-route
  consistency. Mutable budget policies and reservations are owned by Sites D1
  and projected by `worker/provider_budget_policy.js`; current configuration,
  admission and provider readiness are combined by
  `worker/provider_capabilities.js`. These values have different lifetimes and
  cannot be collapsed into a static catalog. The Python
  `src/gpu_control/capabilities.py` models time-bounded hardware, pricing and
  quota evidence for the Python control library; it is not the Sites execution
  capability contract. Modal's compute provider, per-route execution support,
  and adapter-host role are also distinct facts. ADR 0004 is superseded by
  ADR 0005 for Modal reservation authority.
- **Decision:** expose one agent-facing capability read model assembled from
  these separate authoritative inputs. Keep stable provider/route identity and
  billing classification in the generated catalog; keep mutable budgets in
  their owning D1 policy and reservation ledgers; keep readiness derived from
  current configuration, admission and provider evidence. Never infer an
  executable route from a configured adapter host, and never treat a Sites
  reservation as a provider billing cap. Preserve Python's evidence model as a
  separate contract unless a real cross-runtime consumer demonstrates shared
  semantics.
- **Work:** audited the generated provider catalog, D1 budget projection,
  capability read model and existing contract tests. No duplicate test or
  runtime refactor was needed for these boundaries. Keep the Python evidence
  model separate; revisit only when a real cross-runtime consumer requires
  shared semantics.
- **Completion evidence:** the generator validates provider IDs, route
  references, billing classifications and workload-to-route consistency;
  `provider_budget_policy.test.js` checks D1 budget authority, scope and
  fail-closed behavior; `capabilities_and_public_status.integration.test.js`
  checks the composed route projection, admission blocker, adapter-configured
  but disabled Modal GPU, and unconfigured free route. The complete Sites
  suite passes 269/269, its Worker graph is acyclic across 92 modules, and the
  generated registry is current (`npm test` in `sites/gpu-control-sites`).

### A6. Retire the hosted Colab route (supersedes the earlier integration goal)

**Superseding product decision (2026-12-01):** Colab is not one of the
supported compute providers. Do not create new Colab jobs or surface Colab as
an execution candidate. PR #81 removes Colab provider selection, MCP discovery,
capabilities, prepare/submit/recovery, and OAuth routes while preserving
owner-scoped reads of historical run/artifact records and already-applied
migrations. PR #81 remains open and Draft; no production code, Google OAuth
credential, runtime, or session was changed by that source candidate. External
Google runtime/session state was not independently inventoried. Keep the
historical rationale and prior implementation record below for provenance;
this retired integration plan must not be resumed.

- **Historical evidence (2026-11-28):** Google's official hosted Colab MCP exposes
  runtime discovery/allocation, code execution, session/runtime deletion, and
  subscription lookup. It supports Google OAuth/ADC but no dynamic client
  registration. The current official CLI supports headless Linux/macOS
  automation, ephemeral `colab run`, and `colab usage` account CU/balance
  display. Current CLI OAuth tokens use the OS-native keyring, while session
  metadata/history live under `~/.config/colab-cli/`; both are separate from
  Sites D1. Direct CLI jobs do not create Sites run records. A Worker cannot
  launch the CLI. The former macOS Runner, Keychain bearer and `/runner/*`
  path are explicitly retired and must not be restored. Colab's documented
  hosted API does not provide a per-run dollar quote or CU balance.
  **Policy evidence (2026-11-28):** the documented `get_subscription` schema
  returns only the tier, not CU balance. Google's usage policy restricts remote
  control, notebook-UI bypass, and distributed workers on managed runtimes
  when the account is free or has no positive CU balance. A future exact plan
  therefore needs a fresh GPU eligibility check and an explicit owner
  attestation of positive CU in the same native submit confirmation; there is
  no API-backed balance proof or USD ceiling. Free-tier execution without
  positive CU is disallowed. Sites must never purchase a Pay-As-You-Go top-up.
- **Superseded decision:** GPU Control's owner-bound API/MCP is the one product
  control plane; ChatGPT chat/Work is the primary client, not the only client. ChatGPT,
  Codex, and future local/CI clients should use the same plan authorization,
  provider adapters, run ledger, results, and cleanup contract. Implement the
  hosted Colab MCP as a provider adapter with a one-time, owner-scoped Google
  OAuth connection. Encrypt refresh credentials in the Sites trust boundary
  and keep Google tokens away from the agent/workload. The official Colab CLI
  can run standalone CI jobs, but direct CLI jobs are not GPU Control runs. A
  CI execution host can join the product route only through the same
  owner-bound job, lifecycle, artifact, and cleanup contract; it must not
  create a second control plane or silently fork the ledger. Add another
  client only when it can call the shared control-plane contract under the
  same owner identity and authorization.
- **Historical implementation (2026-11-28):** owner-bound Google OAuth and
  encrypted refresh credentials; fixed hosted-MCP client; public immutable
  source prepare; shared exact-plan submit; stable runtime/session/execution
  journal; status-driven recovery; owner-scoped cancellation; bounded checksum
  verified R2 artifacts; shared status/result/list/reconcile routes; provider
  catalog and budget semantics. The same MCP contract is available to ChatGPT/
  Work and any authenticated compatible MCP client. Exact submit requires a
  positive-CU attestation; migration `0039` persists the exact-call value in
  the plan authorization row and treats prior records as false.
- **Historical release gates (no longer an active provider plan):**
  independent security review, production configuration and migrations
  `0034`–`0039`, and one
  owner-authorized bounded GPU run that independently verifies GPU, output
  digests, terminal state, and cleanup.
  No live provider runtime was used by this local validation. The plan
  discloses `network_egress: unrestricted`, unknown account CU/USD cost, no
  automatic top-up or paid fallback, and deletion of only the run-owned
  runtime after artifact collection. No live provider runtime was used in
  source validation. Keep live admission closed until release gates pass.
- **Historical CLI boundary:** `google-colab-cli` can be used directly by an
  authenticated local/CI agent, and its documented `colab run` command is designed for
  ephemeral automation. Such jobs are outside the GPU Control run ledger. A
  client that needs shared history should call the same GPU Control MCP
  lifecycle; do not add a parallel CLI adapter or second run ledger. A Colab
  GPU workflow in GitHub Actions is not authorized by the current `parked`
  policy, which forbids provider-secret references and GPU workflows. Before
  reconsidering it, establish a supported non-interactive identity, ensure the
  exact job is represented in the shared owner/run/budget/cleanup ledger, and
  add an explicit policy exception. Ordinary PR CI must remain offline.
- **Retirement acceptance:** Colab does not appear in provider catalog,
  capabilities, MCP tools, or new-run routing; stale execution calls fail with
  `PROVIDER_RETIRED`; historical run and artifact reads remain owner-scoped;
  existing migrations are preserved; other four-provider contracts pass.
  PR #81's exact-head source checks pass, but merge, deployment, external Google
  runtime/session inventory, and live release verification remain separate
  facts in [Project status](../STATUS.md).

### A13. Release and verify owner-bound OAuth for non-ChatGPT MCP clients

- **Evidence:** source implementation merged via PR #70: DCR, protected resource
  and authorization-server metadata, consent, GitHub subject linking, PKCE,
  audience-bound access tokens, refresh rotation/replay revocation, scopes,
  migration `0036_mcp_oauth_clients.sql`, and a common MCP dispatcher. See
  [`MCP_CLIENTS.md`](../../sites/gpu-control-sites/MCP_CLIENTS.md). This is
  not yet a deployed or live-verified client connection.
- **Decision:** follow
  [ADR 0012](decisions/0012-mcp-oauth-multi-client.md). Add a standards-based
  OAuth authorization flow for external MCP clients, bound to an owner through
  the immutable GitHub subject already verified during account linking. Do not
  expose long-lived personal API keys or create a separate execution ledger.
- **Work:** apply migration 0036, deploy the metadata and callback routes, then
  connect an independent OAuth-capable MCP client to a non-production Site
  without submitting an experiment. Do not enable providers or change budgets
  as part of this handshake.
- **Done when:** two separately configured MCP clients for one linked owner
  see the same plans and runs; a second owner cannot observe or cancel them;
  wrong-audience, expired, revoked, replayed-refresh, and insufficient-scope
  requests fail at the HTTP boundary; and existing ChatGPT auth/schema remains
  compatible. No provider execution is enabled by OAuth itself.

## P2 — reduce module entropy without moving complexity to callers

### A7. Decompose the Sites Worker by domain and narrow tool dispatch — implemented at candidate `1e58f48`

- **Evidence:** `worker/index.js` is the HTTP/MCP composition root and
  `worker/mcp_tool_dispatch.js` routes normalized calls to domain operations.
  Tool schemas, validation, OAuth, owner identity, provider lifecycles, budgets,
  artifact access, and capability projection have dedicated owners. Current
  module-size measurements are dated in the progress log; CI checks the Worker
  import graph for cycles.
- **Work completed:** A87 moved prepare-specific provider and source resolution
  behind `experiment_prepare_dispatch.js`. A647 moves Gateway public run
  redaction and candidate-result revalidation behind the dedicated
  `run_public_view.py` boundary; owner-scoped queries remain in the service.
  The remaining 91-line dispatcher
  validates the authenticated owner and routes normalized, exact-plan calls to
  existing domain lifecycle interfaces. Its provider branches select from the
  persisted approved plan; they do not construct resource policy, budgets,
  transitions, or provider requests. Extracting those branches again would
  relocate routing without creating a deeper owner. The HTTP/MCP entrypoint,
  OAuth and domain operations remain separate.
- **Done when:** each domain owns its validation and transitions; routes call a
  small public interface; no circular imports; tools and response contracts stay
  backward compatible; cross-domain regression suite remains green.
- **Evidence:** the current Worker graph is acyclic and fully reachable across
  92 modules; all 267 Sites tests and exact-head CI checks passed at A89. The
  A90 branch audit and current graph measurements are recorded in
  [`refactoring-progress.md`](refactoring-progress.md). Further domain changes
  return to remaining A8/A9 and P1/P3 tasks rather than adding a routing facade.

### A8. Split test fixtures by contract and reuse domain builders

- **Evidence:** the former monolithic Sites `index.test.js` has been retired;
  A88 separated owner-selected source selection and training authorization,
  A91 split registered-plan preparation from submit/authorization coverage,
  and A92 split owner connections from read-only capability/status tests. The
  Sites integration cases now have domain-oriented files and a shared fixture
  owner. A93 removed a concrete test-shadowing defect in the Gateway database
  suite and added a CI guard against recurrence. A94 separated Gateway
  experiment capability, admission, lifecycle and provider-cleanup contracts;
  A95 separated PostgreSQL lifecycle contracts and added a dedicated DB job.
  A146 split RunPod candidate lease/authorization checks from the provider
  cleanup integration module and kept the new module in Gateway CI. Other
  Gateway store/worker test decomposition remains open; A229 split Gateway
  capability selection from artifact-storage readiness and A230 isolated
  owner-scoped read contracts without changing assertions. A438 separated
  Gateway artifact-read authorization/chunking/expiry from filesystem storage,
  readiness and pruning. A523 separates provider-account lease lifecycle
  contracts from persistence, migration and concurrency contracts, and assigns
  both suites in Gateway CI. A524 separates read-only migration preflight
  contracts from mutation/upgrade tests and centralizes the shared legacy-v1
  schema builder. A526 separates backup data-integrity and service-stop
  attestation contracts, extracting their shared command fixture and assigning
  both suites in Gateway CI. A527 separates plan/submit admission from worker
  authorization and dispatch-fencing contracts, assigning both suites in the
  Gateway API-contract job. A529 separates candidate receipt/cleanup
  integration from worker-owned RunPod lease cleanup and pre-submit recovery,
  assigning each owner to Gateway API-contract CI. A530 separates PostgreSQL
  runtime-role ACLs from restore-time security-definer ownership recovery while
  retaining the dedicated PostgreSQL CI job. A531 moves process-atomic RunPod
  account-lease and submission-intent coverage out of general PostgreSQL
  coordination tests into a provider-intent-owned PostgreSQL suite. Preserve
  runtime contracts and split only along a useful test owner. A544 separates
  provider observation, cleanup, cancellation, and artifact behavior from
  provider adapter plan/submission tests and moves deterministic plan builders
  into a shared owner. A546 separates RunPod v2 HTTP transport, authentication,
  response parsing, and provider-error behavior from fixed payload/plan
  validation, with one shared plan-builder module for both suites. A548 moves
  Modal adapter import-graph traversal and acyclicity cases out of packaging
  tests into the graph module that owns the graph builder, and registers that
  suite explicitly in provider CI. A549 divides workflow environment and
  token-scope inventory contracts from workflow permission and release-policy
  contracts; both suites consume a single test-specific workflow inventory.
  A553 moves five delegated terminal-result and immutable-artifact retrieval
  integration cases into `delegated_result_artifacts.integration.test.js`, so
  lifecycle recovery and result disclosure have separate test owners.
  A597 gives Gateway systemd, deployment environment, worker-image, and Caddy
  contracts focused test owners, retaining one routine-CI assignment per
  module and keeping the real Caddy container test opt-in.
  A598 removes duplicate Kaggle CLI quota-parser examples from the backend
  suite while retaining backend-level fail-closed submission assertions.
  A599 marks A589–A595 completed in source after reconciling their progress
  entries, source commits, and exact-head CI evidence.
  A601 moves environment-template value and credential checks out of the
  systemd unit suite, leaving service secret-file access checks with the unit
  owner. A623 aligns delegated MCP integration-test ownership with the A622
  prepare, submit, existing-run operations, and reconciliation boundaries.
  A625 aligns owner-training state projection tests separately from provider
  observation and terminal-result lifecycle integration tests.
  A643 separates Sites RunPod submit-time cancellation races (five cases)
  from existing-run lifecycle, cleanup and recovery coverage (13 cases), using
  one test-only environment and provider fake. Both suites remain covered by
  the existing Worker test glob; runtime behavior and assertions are unchanged.
  A644 separates Gateway Worker invalid/missing-result rejection from durable
  result, artifact-storage, and cleanup recovery tests; the API-contract CI
  manifest assigns both focused suites exactly once. Assertions are preserved.
  A645 removes a duplicated cleanup-tampering read assertion from the
  candidate-result test; the retained case still mutates persisted cleanup
  evidence and verifies fail-closed reads.
  A651 separates Gateway `ExperimentService` API contracts from Worker
  execution/recovery lifecycle cases, with only their stable setup helpers
  shared and both modules assigned once in API-contract CI (ADR 0421).
  A676 separates Kaggle result-capture tests from provider submission and
  lifecycle tests, sharing only stable runner/run/handle builders and assigning
  both modules once in provider-runtime CI (ADR 0443).
  A677 removes imports retained after the Gateway local-OAuth test splits;
  these files now import only symbols used by their own contracts. A678 gives
  repeated RunPod v2 lifecycle evidence builders one shared test owner while
  preserving the separate v2/v3 completion-key contracts (ADR 0444). A679 gives
  the v1 and v2 REST-client suites one owner for identical urllib response
  fakes, matching their shared HTTP transport boundary (ADR 0445). A680 gives
  the normal and malformed RunPod log-result suites one owner for their shared
  signed challenge, marker encoder, and log-specific identity values (ADR 0446).
  A681 gives the log and S3 result suites one source/workload identity and
  training-result payload builder (ADR 0447). A682 gives the execution-plan,
  provider-adapter, and result tests one approved RunPod plan fixture owner
  while retaining the distinct result-capture fixture (ADR 0448). A683 binds
  the graph and Sites size observations to the exact current PR source snapshot
  and confirms graph counts against their existing architecture scanners
  (ADR 0449). A684 preserves the stable product-code reference separately from
  the measured PR candidate in the architecture map (ADR 0450). A685 migrates
  the fourth approved-plan test consumer and shares the identical submission
  receipt fixture between lifecycle and result tests (ADR 0451). A686 gives
  execution-plan validation and pricing tests one verified RunPod pricing
  evidence fixture (ADR 0452). A687 enforces the reusable-core dependency
  direction against Gateway, Sites host, and provider-runtime import roots,
  including literal dynamic imports (ADR 0453).
- **A193:** added `test_health.py`, `test_client_ip.py`, `test_registry.py`, and
  `test_extensions.py` to the in-process Gateway contract invocation. Their
  heartbeat freshness, proxy trust, provider admission, and provider-agnostic
  lifecycle-extension assertions now run on every matching Gateway CI change.
- **A194:** added `test_candidate_receipts.py`,
  `test_candidate_result_read.py`, `test_provider_evidence.py`, and
  `test_free_provider_inventory.py` to the same job. Signature verification,
  tamper detection, evidence freshness, and fail-closed free-quota inventory
  selection are now explicit CI contracts.
- **A195:** `gpu_gateway.signed_authorization` now owns the identical
  flat-envelope canonicalization, PEM loading, signature decoding, and
  Ed25519 verification previously implemented in both authorization bridges.
  Domain authorization policies and error classes remain distinct. ADR 0082
  records the boundary.
- **A192:** moved liveness/readiness, local CPU admission, and artifact-storage
  readiness checks from `test_http_auth.py` into `test_readiness.py`. Both
  focused modules are now explicit inputs to provider/Gateway CI.
- **A190:** split `test_capacity_monitor.py` from `test_deploy_units.py` so
  probe filesystem behavior, machine-readable CLI events, and the event schema
  have an independently runnable test owner. The systemd timer remains in the
  deployment module because it verifies installation and service wiring.
- **A597:** completed in source; ADR 0383 records the deployment-test ownership
  boundaries and CI assignment.
- **A598:** completed in source; ADR 0384 records parser ownership and keeps
  quota-denial behavior covered at the backend boundary.
- **A600:** preflight and provider lifecycle contracts are now separate,
  share one focused fixture owner, and both run in provider-runtime CI (ADR
  0385).
- **A601:** completed in source; ADR 0386 assigns environment-template values
  to the environment ownership suite and per-service secret-file access to
  systemd unit tests.
- **Work:** partition tests by domain and lifecycle; extract only stable test
  builders. Preserve explicit failure cases and avoid generic fixture engines.
- **Done when:** a contributor can run one domain's tests and understand its
  setup; full CI still covers public schemas, migrations, replay and cleanup.

### A9. Consolidate Python/Gateway provider runtime duplication by consumer

- **Status:** canonical provider implementation and import boundary are
  complete in the PR #82 source candidate; exact-head CI passes and independent
  Security Review found no actionable issues.
- **Evidence:** Kaggle and Hugging Face provider implementation has one
  canonical owner under `sites/gpu-control-sites/modal/provider_runtime/`.
  Gateway registry, worker, and free-provider inventory import the private
  `gpu_gateway._provider_runtime` namespace, and Docker images package the
  shared implementation. The five unreferenced top-level Gateway aliases were
  removed after source, workflow, packaging, and documentation searches found
  no repository caller or published import contract (ADR 0313). An architecture
  test rejects their return. Root `src/gpu_control` remains a separate reusable
  control library; it has no reverse imports from Gateway or the Sites provider
  runtime, while Gateway consumes its capability, selection, pricing, and
  execution contracts.
- **A364:** Gateway's provider identifier grammar now has one owner in
  `gpu_gateway.provider_identity`; persisted-state checks, Pydantic contracts,
  workload configuration, and provider-scoped key IDs consume that rule. The
  reusable Python core's distinct grammar remains separate. See ADR 0203.
- **A250:** migrated provider behavior tests to the canonical Sites runtime
  namespace. The later caller inventory in ADR 0313 removed the obsolete
  compatibility paths and identity-only tests.
- **Work:** keep one provider implementation for Kaggle/HF semantics and use
  the canonical private runtime namespace. Reintroduce an old path only for a
  verified external caller or an explicit public import contract.
- **Done when:** one implementation owns each provider protocol, with
  compatibility facades only where a real external caller needs them. The
  service-level Gateway retirement decision remains open under A4.

## P3 — standards that prevent regression

### A10. Normalize shared protocol invariants without conflating boundary schemas

- **Work:** inventory which plan, observation, cleanup, artifact, capability,
  and typed-error semantics are actually shared across runtime boundaries.
  Give each shared field set, enum, binding rule, and error mapping one
  versioned authority, then generate bindings or run cross-language fixtures.
  Keep boundary-specific payload schemas with the component that owns their
  meaning and validation.
- **Done when:** each shared semantic invariant has one authority and every
  consumer that implements that invariant passes the same relevant conformance
  cases. Each distinct boundary schema has one named owner, explicit version
  and unknown-field behavior, and evidence that its producer/consumer contract
  is tested. Identical full-payload schemas are not a completion requirement
  when the payloads carry different responsibilities.
- **Current partial:** the Sites authenticated adapter boundary validates the
  delegated experiment versioned outer success envelope and preserves
  provider-specific state. RunPod relay and training routes retain distinct
  result contracts. Public run and cleanup state vocabularies are generated
  across Worker and Modal; provider observation states, cleanup claims, and
  nested result run IDs fail closed at their adapter boundaries. D1's stored
  cleanup values remain separately owned by SQL constraints. Cross-runtime
  stable provider-adapter HTTP error code/status pairs are now also generated
    across Worker and Modal; unknown remote codes and disallowed status pairs
    fail closed. The provider/workload catalog now generates bindings for both
    Worker and Modal, and Modal capabilities derive provider/workload entries
    from that authority. A161-A162 generate and conformance-test the private
    ZeroGPU artifact reference across Sites, Modal, Gateway config and the
  pinned Space boundary. A164 now owns the version-2 provider-adapter plan's
  top-level field set in one generated Worker/Modal contract and rejects
  unknown or missing fields on both sides. A165 runs shared exact-shape,
  missing-field, unknown-field and version conformance cases through both
  adapters. A166 extends the same cases to registered provider/workload,
  source, manifest, image, owner-digest shape, budget classification, fallback,
  runtime and parameter invariants; Worker reuses its prepare validator for
  fixed provider parameters. A167 adds shared provider observation acceptance
  cases across Modal translation and Worker persistence boundaries while
  preserving each layer's validation responsibility. A170 centralizes RunPod
  receipt variants without merging provider-specific cleanup evidence; live
  Modal account evidence remains adapter-owned. A174 binds provider-runtime
  observation validation to the generated state authority. Full observation
  schemas and richer capability conformance remain open. Cross-provider receipt
  unification is intentionally excluded because the existing evidence forms
  authorize different recovery claims (ADR 0416). A636 extends the shared
  provider-observation fixture to the retained
  Gateway normalizer and binds any nested result run ID to the active Gateway
  job while preserving its separate artifact/receipt shape. A639 makes the
  Gateway conformance test pin the shared fixture version, matching Worker and
  Modal. A640 generates the legacy Gateway MCP output schema from the same
  canonical JSON source used by Worker and Modal. A641 gives the adapter-owned
  owner-training readiness projection a strict generated field contract and
  fails closed on unknown or inconsistent readiness claims; its owner, budget,
  and admission inputs remain Sites-owned (ADR 0418). Broader provider
  capability projections still have different owners and are not yet one
  common schema; the Modal adapter's own provider/workload/readiness projection
  is now strict and catalog-derived (ADR 0419), while Gateway's local readiness
  model remains separate. Full capabilities conformance across these distinct
  read models is not a goal; remaining A10 work must identify a concrete shared
  semantic duplicate or an untested boundary contract rather than pursue full
  payload parity. A538 moves
  provider-adapter conformance cases out of the behavior-test
  module, wires their dedicated suite into Gateway CI, and makes the shared
  `Observation` model own terminal-state interpretation; Kaggle and Hugging
  Face cleanup now use that generated state contract. A539 adds a packaging
  contract that fails if either of the separated contract/behavior modules is
  removed from the Gateway CI invocation. A558 gives Worker training cleanup
  alias parsing one owner and checks its canonical, legacy, conflicting, and
  unknown cases against the same fixture consumed by the Modal runtime (ADR
  0348); full provider cleanup receipts remain a separate open contract.
- **Boundary rule:** ADR 0074 keeps provider-observation validation local to
  each trust boundary and uses shared cases only for genuinely common state,
  cleanup-claim, and run-binding semantics. ADRs 0415, 0416, and 0419 preserve
  Gateway artifact/receipt, provider cleanup evidence, and local versus Modal
  capability projections as distinct contracts. Do not reopen those decisions
  as generic schema unification tasks without new evidence of duplicated
  meaning.
- **A559:** split Gateway v2 plan and result contract tests into separate CI
  owners, with one shared test-only plan/result builder module (ADR 0349).
- **A560:** route all provider cleanup claim extraction and validation through
  the output-policy owner; reject within-response conflicts before persistence
  while preserving monotonic reconciliation across separate polls (ADR 0350).
- **A561:** split PostgreSQL runtime-role ACL, role-hardening, slot-release,
  and protected-access regressions into independent tests while retaining the
  existing disposable PostgreSQL CI owner and all 62 privilege assertions
  (ADR 0351).
- **A562:** split effective-role PostgreSQL Store paths into CPU terminal
  release, provider cleanup, pre-submit abort, observation-lock serialization,
  and paid-authorization read tests while preserving the existing DB job
  registration and all original assertions (ADR 0352).
- **A563:** give PostgreSQL runtime-role setup one test-support owner shared by
  ACL and effective-Store suites; preserve deliberate over-grants before
  reapplying the privilege policy, and guard against test-local setup copies
  (ADR 0353).
- **A564:** generate Gateway's provider-observation state tuple from the same
  lifecycle JSON as Worker and Modal, while keeping Gateway's richer
  artifact/receipt observation shape independently owned (ADR 0354).
- **A565:** make Gateway's `Observation` runtime checks enforce its declared
  result, inline-artifact tuple, and candidate-receipt shapes at the canonical
  normalization boundary; retain provider-specific cleanup vocabularies
  (ADR 0355).
- **A566:** validate each inline artifact member and the field types owned by
  `ArtifactPayload`, so malformed tuple entries fail at the backend contract
  rather than during persistence (ADR 0356).
- **A567:** give Gateway-owned cleanup state values one typed owner across
  results, API, workers, recovery and lease persistence; keep provider cleanup
  claims and immutable migration history distinct (ADR 0357).
- **A568:** move nullable persisted JSON decoding to the shared strict JSON
  codec and migrate registered-source/artifact discovery and run-list reads,
  preserving caller fallbacks while rejecting duplicate keys (ADR 0358).
- **A569:** migrate Worker optional stored/configuration JSON reads to the same
  strict nullable codec while preserving field bounds, domain validation, and
  caller-specific failure mapping; guard the consumer list in architecture
  CI (ADR 0359).
- **A570:** route every Worker JSON text read through `json_codec.js`, preserve
  caller exception mapping, and enforce that no other runtime module calls
  native `JSON.parse` (ADR 0360).
- **A571:** route GitHub source API response bytes through the shared strict
  Python JSON owner while retaining the source byte limit, domain checks, and
  public error mapping (ADR 0361).
- **A572:** remove Gateway OIDC's duplicate strict JSON parser while preserving
  streaming bounds, response-shape validation, and sanitized OIDC errors
  (ADR 0362).
- **A573:** route Gateway HTTP JSON bodies through the strict shared decoder,
  preserving request bounds and public error contracts (ADR 0363).
- **A574:** preserve JSON-RPC invalid-request classification for rejected
  non-finite numbers while keeping shared decoding strict (ADR 0364).
- **A575:** use the strict JSON owner for untrusted owner-bound experiment
  cursors while preserving their size, shape, and error contracts (ADR 0365).

### A11. Inventory and normalize configuration

- **Work:** enumerate env vars by owner, secret/config type, provider, stage,
  default, validation, and current consumers. Centralize parse/validation by
  domain; reject contradictory or orphaned settings. Never print secret values.
- **Done when:** every runtime setting has one owner and test; no undocumented
  magic fallback or stale configuration can advertise an unavailable route;
  architecture checks reject raw callback-setting reads in route modules.
- **Current partial:** Source-level setting ownership is covered in
  `configuration-ownership.md` and its executable contracts: statically named
  Worker settings, Modal runtime environment reads/projections, and all 59
  legacy Gateway environment names with defaults, validators, and consumers.
  A554 moves the Modal setting-reader and process-environment-handoff owner
  maps into `contracts/modal-environment-ownership.json`; the AST ownership and
  packaging suites now load the same machine-readable contract (ADR 0344).
  A555 moves the static Sites Worker setting-to-reader map into
  `contracts/worker-environment-ownership.json`; the architecture scanner and
  configuration inventory now consume that same authority (ADR 0345).
  A556 moves the fixed RunPod adapter operation owner out of the Modal/FastAPI
  composition root and into `provider_adapter_runpod.py`; its offline behavior
  tests now cover exact claim replay and owner/job binding (ADR 0346).
  A649 moves the identical local Gateway runtime environment shared by API,
  migration, worker, and supervisor into one Compose anchor, while keeping the
  artifact directory limited to processes that mount the artifact volume.
  Workflow permission grants and scopes have a separate source inventory
  under A313. These checks establish repository ownership and template
  coverage only; they do not establish installed host files, effective hosted
  settings, deployed revisions, secret grants, or provider-account state.
  Remaining source-analysis limits include arbitrary computed-key/data-flow
  behavior beyond the explicit Modal/Worker allowlists. A11 stays open for
  deployment-stage inventories and external-state verification, not for the
  already-covered name inventories. The history of parser, resource, and test
  ownership changes remains in the append-only progress log.

### A12. Add architecture checks only after rules have an owner

- **Work:** enforce generated registry freshness, forbidden dependency
  directions, no control imports from workload payloads, migration append-only
  policy, schema parity, source/deployment status labels, and unique
  top-level Gateway test names in CI where each rule has a concrete regression.
- **Done when:** checks reject an actual known regression and give a local,
  actionable message; avoid broad lint rules with no established invariant.
- **Current coverage:** append-only migration history, generated contract and
  registry freshness, Worker dependency/configuration ownership, Python core and
  Gateway package boundaries, duplicate Gateway test names, duplicate repository
  map table rows, and the workload import boundary have focused checks in CI.
  A545 adds a no-effectful-dependency
  guard for the Modal provider plan contract. This list records only source-level
  invariants; it does not establish release or deployment readiness. A687
  extends the reusable-core boundary to reject both static and literal dynamic
  imports of Gateway, Sites host, and separately packaged provider runtime.
- **A652 (completed in source):** establish the authority order for policy,
  release facts, active architecture work, and module ownership; mark the early
  user specification and October implementation snapshots as historical inputs
  so their stale provider/hosting plans are not revived (docs test enforced).
- **A653 (completed in source):** move the shared Sites HTML shell, escaping,
  and fixed security headers into one leaf module; have OAuth and training
  routes import it directly, remove helper injection from the composition
  root, and guard the exact consumer boundary (ADR 0422).
- **A654 (completed in source):** make `http_request_body.js` the single owner
  of Sites request media-type matching; migrate entrypoint and OAuth callers
  and guard against duplicate implementations (ADR 0423).
- **A655 (completed in source):** extract Worker scalar-setting ownership
  verification from the composite architecture script and unit-test its source
  reader scanner while retaining the existing CI invocation (ADR 0424).
- **A656 (completed in source):** isolate GitHub App, OAuth, exact-repository
  source access, and repository-identity architecture checks behind one
  domain-specific check called by the existing CI entrypoint (ADR 0425).
- **A657 (completed in source):** separate Worker SQLite migration-fixture and
  canonical-JSON test-infrastructure checks from runtime architecture rules
  while retaining them in the same CI entrypoint (ADR 0426).
- **A557 (completed in source):** keep the
  `GITHUB_CONNECTION_REQUIRED` explanation identical across owner connection
  status and repository listing; the integration contract checks both tools
  return the same message (ADR 0347).
- **A602 (completed in source):** refresh the repository architecture map's
  graph checkpoint and measured module sizes against the current PR source
  tree, and describe generated cross-runtime coverage without implying full
  schema parity.
- **A603 (completed in source):** route external OIDC owner-key derivation
  through the canonical Gateway identity owner and extend the AST architecture
  guard to all authentication and migration consumers (ADR 0387).
- **A604 (completed in source):** give Gateway local OAuth and external OIDC
  one PKCE S256 derivation, remove the duplicate test helper, and guard both
  runtime callsites (ADR 0388).
- **A605 (completed in source):** share the Modal lifecycle `put` fake across
  five test suites, add the previously omitted custom-training lifecycle suite
  to CI, and guard test-double ownership (ADR 0389).
- **A606 (completed in source):** split Modal adapter packaging, authority, and
  lifecycle wiring architecture tests into focused suites and register each in
  provider-runtime CI (ADR 0390).
- **A607 (completed in source):** use the shared Python core's lowercase
  32-hex syntax for Gateway backup run identities and test the single owner
  and rejection boundaries (ADR 0391).
- **A608 (completed in source):** centralize Gateway artifact scope-directory
  and blob-file name validation in the artifact identity module; migrate both
  backup and permissions-migration callers (ADR 0392).
- **A609 (completed in source):** centralize artifact SHA-256 validation for
  storage and backup consumers without merging unrelated digest contracts
  (ADR 0393).
- **A610 (completed in source):** refresh repository-map graph and module-size
  checkpoints against the current PR source tree and re-run graph guards.
- **A611 (completed in source):** centralize hashed artifact scope and blob
  filename derivation across runtime storage and backup verification, with
  golden values preserving the on-disk layout (ADR 0394).
- **A612 (completed in source):** refresh the repository-map Gateway edge
  count after A611 added the shared artifact identity dependency.
- **A613 (completed in source):** route Gateway `ArtifactMetadata` digest
  validation through the artifact identity pattern owner while preserving
  separate contracts for unrelated digest fields (ADR 0395).
- **A614 (completed in source):** separate local container security/image
  policy tests from backend lifecycle/result tests and assign both suites in
  Gateway API-contract CI (ADR 0396).
- **A615 (completed in source, superseded by A620):** replace four duplicate
  signed-test-payload JSON encoders with a shared adapter over
  `gpu_control.canonical_json` and enforce that ownership (ADR 0397).
- **A616 (completed in source):** centralize Docker daemon readiness for all
  four opt-in container integration modules, preserve timeout/error handling,
  and enforce the shared precondition contract (ADR 0398).
- **A617 (completed in source):** centralize source loading for Gateway AST
  architecture tests and enforce unique ownership and migrated callers
  (ADR 0399).
- **A618 (completed in source):** route Gateway Hugging Face artifact/Space
  allowlist validation through the generated namespace matcher, preserving
  uniqueness and error behavior (ADR 0400).
- **A619 (completed in source):** centralize the shared Ed25519 signing-key
  label grammar across provider evidence, receipt suffixes, and Settings key
  maps while retaining domain-specific scopes (ADR 0401).
- **A620 (completed in source):** make `gpu_control.canonical_json_bytes` the single
  owner of canonical JSON byte encoding for fingerprints, signatures, opaque
  cursors, and persisted authorization envelopes; migrate runtime and test
  callers, and remove the obsolete test-only encoder adapter (ADR 0402).
- **A621 (completed in source):** split Sites RunPod exact-plan submission from
  existing-run status, cancellation, reconciliation, and cleanup; migrate the
  dispatcher and tests, remove the submission re-export, and enforce direct
  ownership in Worker architecture checks (ADR 0403).
- **A622 (completed in source):** separate adapter-backed delegated plan preparation
  and persistence from exact-plan authorization, budget/lease reservation, and
  provider submission; migrate their distinct dispatchers and enforce both
  operation owners in Worker architecture checks (ADR 0404).
- **A623 (completed in source):** split delegated provider integration tests
  into existing-run operations, reconciliation, and end-to-end preparation/
  submission suites, preserving every assertion and automatic Sites CI coverage
  (ADR 0405).

## Open architecture decisions (documented, not a UI queue)

This section is a repository note for decisions that need evidence or a product
choice. It is not a ChatGPT confirmation screen, approval workflow, or pending
action in the product. No user action is waiting here.

1. Can the legacy Gateway package and Compose/systemd deployment contract be
   retired without breaking an external operator? Repository CI and current
   Sites flow do not use that service, but external consumers are not observable
   from this checkout.
2. What strict execution profile, cancellation guarantee and cost evidence are
   required before RunPod can execute arbitrary owner-selected repository
   code? The implemented owner-selected route currently covers Modal; fixed
   Kaggle/HF/RunPod workloads do not imply this capability.

**Resolved:** Colab is retired from product execution; preserve only owner-bound
historical reads and already-applied migrations. See A6 and PR #81. Modal CPU,
fixed GPU, and training reservations share the Sites
compute budget in ADR 0005; the implementation merged via PR #70. Deployment
availability is recorded in [Project status](../STATUS.md). While the
remaining decisions are open, continue
documentation truth repair, module inventory, source-only tests and
non-production refactoring. Do not enable provider admission or remove a
potentially live contract.

## Batch record template

For each implementation round record: goal and observed baseline; files and
public contracts touched; old callers migrated; deleted/retained compatibility
and why; local validation and exact-head CI; review result; source SHA; merge,
deployment and live acceptance as separate fields; remaining backlog IDs.

Detailed completed-batch evidence belongs in
[`refactoring-progress.md`](refactoring-progress.md), not in this task pool.

### A576 — Strictly decode operator JSON configuration (completed in source)

Use the shared strict JSON owner for the operator-selected workload registry
and local CPU policy. Preserve source precedence, schema validation, and
fail-closed admission behavior. Architecture consumer enforcement and duplicate
key regression tests are included. Exact-head CI is recorded in the progress
log; PR #74 remains the review/release boundary.

### A577 — Remove the unused provider challenge implementation (completed in source)

Repository-wide call-site inspection found `provider_account_challenge.py` had
no callers; active lease persistence uses `provider_challenge.py`. Removed the
dead duplicate, its stale canonical-JSON contract entry, and marked ADR 0269
superseded by ADR 0367. Challenge behavior and storage contracts remain owned by
the active provider challenge module.

### A578 — Use shared JSON codecs at provider boundaries (completed in source)

Modal Sandbox metrics now use the strict object decoder; malformed or ambiguous
metrics remain omitted without changing exit-code-based run state. Provider
challenge serialization and normalization now use the shared canonical JSON and
strict object owners. Both consumers are in the architecture contract, with
regression coverage for duplicate and non-finite metrics.

### A579 — Use the shared JSON decoder in Project Control (completed in source)

Replace the runner's duplicate JSON hooks with `gpu_control.json_object`, while
mapping failures to its existing stable rejection messages. Preserve caller
size and schema checks. The intentionally isolated container parser remains
local because the image receives only runner-generated `.execution.json`.

### A580 — Use shared hex syntax in Project Control (completed in source)

Project Control commit SHA and image digest checks now consume the canonical
patterns from `gpu_control.hex`. Expanded the AST/source ownership guard to
cover Project Control runtime modules, preventing local lowercase-hex grammar
from reappearing.

### A581 — Give Ed25519 signature text one wire-format owner (completed in source)

`gpu_control.signature_encoding` owns the strict, canonical unpadded URL-safe
Base64 representation of 64-byte Ed25519 signatures. Gateway observation,
authorization, and candidate-receipt domains keep their signing claims,
verification policy, and public errors while translating this codec's narrow
encoding failures. A source-ownership guard prevents these consumers from
reintroducing a private alphabet, length check, or Base64 codec.

### A582 — Route Worker lowercase-hex checks through its codec (completed in source)

Use the generated `hex.js` predicates/fragments for Worker GitHub OAuth state,
provider-adapter run IDs and fingerprints, training result digests, and MAP
checkpoint filenames. Make the architecture guard detect both `[0-9a-f]` and
`[a-f0-9]` spellings so character-class order cannot evade the owner check.
Preserve each compound identifier's domain-specific structure and reject
trailing-newline values consistently with the exact-value hex contract.

### A583 — Centralize fixed-length OAuth base64url validation (completed in source)

Extend `worker/base64url.js` with one canonical URL-safe token predicate bound
to an expected byte length. Use it for 32-byte MCP OAuth state, PKCE challenges,
authorization codes and access/refresh tokens, plus 24-byte public client IDs.
Preserve protocol prefixes and domain errors at their existing owners. Reject
noncanonical unused pad bits consistently and guard against reintroducing
fixed-length base64url regexes in Worker consumers.

### A584 — Keep architecture graph measurements single-source (completed in source)

Store all four source graph counts in one table in `repository-map.md`. Keep
Python core, Gateway, and Modal counts tied to their source analyzers; extend
the Sites Worker architecture check to validate its module and edge counts
against the same table. Refresh the source checkpoint and remove the duplicate
count list so architecture drift cannot hide between two documentation copies.

### A585 — Give OAuth PKCE S256 derivation one owner (completed in source)

Move the duplicated verifier-to-challenge operation out of GitHub App and MCP
OAuth orchestration into `worker/oauth_pkce.js`. Compose the existing SHA-256
and Base64URL owners, validate the RFC 7636 verifier alphabet/length at the
shared boundary, and enforce the ownership rule in the Worker architecture
check. Keep OAuth flow state, cookies, scopes, authorization, and domain errors
with their current owners.

### A586 — Give OAuth PKCE verifier validation one owner (completed in source)

Move the repeated RFC 7636 verifier alphabet and 43–128 character validation
from the GitHub callback and both token-exchange paths into
`worker/oauth_pkce.js`. Preserve each boundary's existing error response and
prevent local copies through the Worker architecture guard.

### A587 — Give RunPod provider job IDs one syntax owner (completed in source)

Share the exact 4–128 character provider-managed Serverless job ID contract
across provider API requests/responses, lifecycle recovery, terminal lease
handling, and cleanup receipts. Keep the account-lease store's broader
1–128-character persistence contract distinct; it serves its own boundary.

### A588 — Share ordinary experiment idempotency-key syntax (completed in source)

Give the 8–128 character ordinary prepare key grammar one owner, shared by
runtime validation for standard, registered, ZeroGPU, Gateway, and RunPod
prepare plus the public MCP schema. Preserve the separately constrained
owner-training key contract.

### A589 — Generate MAP training label validation cross-runtime (completed in source)

Give the MAP dataset and run-name lexical rule one contract source, generating
Worker validators, MCP schema pattern, and Modal Python validation. Preserve
the labels' separate semantic roles and existing path-containment check; ensure
both runtimes reject trailing line terminators consistently.

### A590 — Give padded standard Base64 decoding one Worker owner (completed in source)

Use one strict, exact-value standard Base64 decoder for PEM, provider keys,
RunPod completion markers, GitHub source file contents, and adapter HMAC
configuration. Preserve each boundary's encoded-size, decoded-size, key-size,
and stable error policies. Keep URL-safe Base64 as a distinct encoding owner.

### A591 — Give GitHub user access and refresh tokens one syntax owner (completed in source)

Share the exact `ghu_` access-token and `ghr_` refresh-token grammar across
GitHub App installation binding and GitHub user OAuth exchange/refresh. Keep
token lifecycle, scopes, expiry, storage, and boundary errors with their flow
owners; reject trailing line terminators exactly.

### A592 — Enforce GitHub token kind at the encrypted vault boundary (completed in source)

Make the token vault validate `access` values with the shared `ghu_` contract
and `refresh` values with the shared `ghr_` contract before encryption. Preserve
the vault's identity-bound AES-GCM envelope, existing error mapping, and
read-compatibility for already stored records.

### A593 — Validate GitHub token kind after decryption (completed in source)

After opening an identity-bound token envelope, validate the plaintext against
the shared token-kind contract before returning it to refresh or repository
access callers. Reject corrupt or mismatched persisted credentials with the
existing unavailable-credential error.

### A594 — Give custom-training artifact manifests one contract owner (completed in source)

Share path grammar, path-derived IDs, item/size limits, manifest shape and
duplicate rejection between the trusted job's manifest producer and the Modal
backend's result/artifact validator. Keep filesystem safety and checksum reads
at their separate trust boundaries.

### A595 — Give custom-training metrics one contract owner (completed in source)

Share metrics key/value syntax, finite-number checks, value count, byte limit
and manifest shape between the trusted job's metrics producer and Modal
backend's result validator. Keep duplicate-key JSON parsing, filesystem reads,
and checksum calculation at their respective trust boundaries.

### A596 — Give provider-runtime lowercase hexadecimal syntax one owner (completed in source)

Centralize exact lowercase ASCII hexadecimal validation in the provider-runtime
package shared by Gateway and Modal.
Keep length and meaning at each caller, including the Git SHA-1 semantic owner;
preserve generated cross-runtime artifact schemas and the separately packaged
ZeroGPU workload as independent contracts. Include the helper in every
Modal image source list that explicitly packages dependent modules and guard
against new inline fixed-length hex grammars.

### A624 — Centralize the Sites provider-adapter integration-test environment (completed in source)

Give the repeated provider-adapter URL and dummy credentials one test-fixture
owner. Migrate all integration-test callers, preserve the distinct training
authorization credentials through a named fixture profile, and enforce the
boundary in the Worker architecture check. Leave provider-client unit inputs
explicit because their configuration validation is the behavior under test.

### A625 — Split owner-training lifecycle integration tests by state owner (completed in source)

Split owner-visible list/status projection cases from provider observation,
terminal reconciliation, cleanup, and result persistence cases. Preserve every
existing assertion, use the established integration-test discovery command,
and keep the split aligned with `training_plan_state.js` and
`training_provider_observations.js` ownership (ADR 0407).

### A626 — Give RunPod REST clients one fixed-origin HTTP transport owner (completed in source)

Share request construction, fixed-origin Bearer auth, bounded reads, HTTP/network
error mapping, 204 handling, and JSON decoding between REST v1 and v2. Keep
version-specific admission, response shape, error disclosure, and normalization
at their existing client boundaries (ADR 0408).

### A627 — Share the owner-run identity claims in Kaggle and Hugging Face handles (completed in source)

Give provider-runtime `contracts.py` one implementation for the common run ID,
plan fingerprint, image digest, and integer start-time binding used by Kaggle
and Hugging Face Space. Preserve each provider's resource identity, source
revision, request identity, runtime bounds, and lifecycle (ADR 0409).

### A628 — Keep the architecture map tied to the measured source checkpoint (completed)

Refresh the repository-map source checkpoint after each runtime source change.
The architecture graph count test proves that measured module and edge counts
still match, but it does not prove that the documented source commit is
current. Record the latest runtime-source commit separately from the hosted
release checkpoint and verify the map at each architecture batch.

### A629 — Make invalid provider-observation fixtures fail for their named reason (completed)

Build Worker conformance inputs from every field in the shared observation
fixture, and persist the expected run ID in the test database for invalid
cases. This ensures scalar/array results, cleanup claims, lifecycle states,
and nested run identity are rejected by their own validators rather than by
an unrelated run-identity mismatch.

### A630 — Give persisted training evidence decoding one owner (completed in source)

Use one bounded strict-JSON reader and cleanup-alias normalizer for the
persisted `provider_result_json` and `provider_observation_json` columns.
Keep their allowed lifecycle-state sets distinct at the projection call sites;
legacy terminal results remain a recovery source and do not expose payloads
without independent cleanup confirmation. Update the architecture guard to
enforce the shared-reader and distinct-state-set boundary instead of naming
the removed helper.

### A631 — Validate persisted RunPod cleanup receipt variants (completed in source)

Make the RunPod receipt owner validate the same three exact variants it
constructs before recovery uses a receipt to release an account lease. Preserve
the historical omission of `provider_managed` while rejecting contradictory,
unknown, or malformed fields, and bind the receipt job ID to the run and lease;
do not reinterpret other providers' receipts.

### A632 — Share bounded UTF-8 output truncation across Gateway (completed in source)

Remove the duplicate byte-bounded text reader from `gpu_gateway.backends` and
consume the provider runtime's established `bounded_text` owner. Keep the
Gateway import name for its existing in-repository test consumer, and assert
that both routes call the same function. Preserve byte limits, replacement
decoding at a split UTF-8 character, and the truncation flag (ADR 0411).

### A633 — Share exact candidate-success observation validation (completed in source)

Move the identical provider/source/GPU/exit success predicate used by Kaggle
and Hugging Face into `provider_runtime.contracts`. Require the observation
state to be exactly `succeeded` and an integer zero exit code; retain Kaggle's
checksum requirement and Hugging Face's own source/resource/artifact checks
(ADR 0412).

### A634 — Share staged Orbitune payload digest folding (completed in source)

Keep Kaggle and ZeroGPU file-selection, root-entry, and symlink policies
provider-specific, but route their ordered staged files through one SHA-256
framing implementation. Preserve each existing digest exactly and protect both
payload-specific file sets with fixed vectors (ADR 0413).

### A635 — Require exact integer provider result fields (completed in source)

Reject booleans and integral floats where Kaggle reports its exit status and
fixed step count, and where Hugging Face ZeroGPU reports its exit code. Keep
provider-specific result schemas separate (ADR 0414).

### A636 — Run shared provider observation cases through Gateway (completed in source)

Validate provider cleanup claims in Gateway's provider-observation model and
bind nested result run IDs at the worker normalization boundary. Run the same
shared valid/invalid observation fixture through Gateway, while retaining its
richer inline artifact/candidate-receipt shape and its distinct Gateway-owned
run cleanup vocabulary (ADR 0415).

### A637 — Refresh architecture and release evidence checkpoints (completed)

Re-measure the named module hotspots and graph against the current runtime
source, then refresh the architecture-map date and compact Project Status PR
evidence. Record current GitHub state separately from hosted product state.
Use exact-body clone scans as candidate evidence only; retain generated copies,
versioned API behavior and separately deployed workloads where extracting a
shared layer would increase coupling or packaging cost.

### A638 — Keep cleanup proof ownership aligned with provider evidence (completed)

Document that the shared cleanup-state projection does not imply one
cross-provider receipt schema. Preserve RunPod lease-release receipts, Modal
CPU bounded-lifetime absence evidence, the legacy Runner origin-classification
read, provider observations, and owner-training confirmation timestamps under
their existing owners. Add an architecture check that prevents the RunPod
receipt module from spreading into other provider domains (ADR 0416).

### A639 — Pin the Gateway provider-observation fixture version (completed)

Assert the shared provider-observation fixture version in Gateway conformance,
matching the Worker and Modal consumers so a version change requires explicit
review at all three boundaries.

### A640 — Generate the Gateway MCP output schema from the canonical contract (completed)

Replace the duplicate Gateway `EXPERIMENT_OUTPUT` literal with a generated
module from the existing MCP result-envelope JSON. Check generated freshness
and assert that the Gateway tool surface uses the generated schema (ADR 0417).

### A641 — Strictly validate adapter owner-training readiness (completed)

Generate the readiness field/blocker authority for Worker and Modal. Validate
the exact adapter projection and consistency of its readiness claims before
Sites combines it with owner, GitHub, budget, and admission state (ADR 0418).

### A642 — Validate the adapter capabilities projection against registries (completed)

Generate the adapter machine-state and provider-entry field sets. At the Sites
boundary, require exact provider/workload membership and order from the shared
catalogs and reject unknown fields or inconsistent fallback claims. Keep the
legacy Gateway readiness read model separate (ADR 0419).

### A658 — Isolate Worker cryptographic ownership checks (completed)

Move Base64/base64url, GitHub token syntax, encrypted-token validation, PKCE,
secure-random, and byte-to-hex ownership assertions into a focused checker.
Keep it invoked by the existing composite architecture command and preserve
all checks unchanged (ADR 0427).


### A659 — Isolate Worker artifact ownership checks (completed)

Move the R2 binding/storage and artifact chunk-limit ownership assertions into
a focused checker. Keep it in the composite architecture command and preserve
the current storage and transfer contracts (ADR 0428).


### A660 — Isolate Worker HTTP codec ownership checks (completed)

Move bounded external response-body and shared strict JSON codec assertions
into a focused checker while preserving invocation from the composite
architecture command (ADR 0429).


### A661 — Split GitHub multi-installation access tests (completed in source)

Move installation enumeration, account rename, partial removal, and
multi-installation disconnect cases into a dedicated integration suite. Keep
exact repository authorization cases in their existing owner and both suites
in the Worker test glob (ADR 0430).


### A662 — Remove the unused MCP scope alias (completed in source)

Remove the unreferenced `parseMcpScopes` export that only forwarded to the
private scope parser; keep OAuth behavior and the actual parsing owner intact
(ADR 0431).


### A663 — Align lowercase-hex zero-length behavior (completed in source)

Reject zero-length lowercase hex in the packaged Modal helper, matching the
Worker and Python core contract. Keep the Modal implementation self-contained
and cover empty input explicitly (ADR 0432).


### A664 — Isolate Worker domain dependency guards (completed in source)

Move provider journal mutation ownership and Worker domain dependency-direction
assertions into a focused architecture checker. Keep graph discovery and
invocation in the existing composite command; preserve all assertions (ADR 0433).


### A665 — Share owner-training artifact range reads (completed in source)

Use one private file-range reader for Modal owner-training checkpoints and
declared artifacts. Preserve distinct path, checksum, and response contracts;
validate exact file size and bound each read (ADR 0434).


### A666 — Generate the cross-runtime artifact chunk limit (completed in source)

Give the MCP artifact byte-range maximum one JSON contract and generate the
Worker and Modal Python constants. Migrate all consumers, retain distinct
storage-object and provider payload limits, and enforce generated-output and
consumer ownership in tests (ADR 0435).


### A667 — Bind RunPod plans to one configuration snapshot (completed in source)

Parse the RunPod environment once per prepare call and use that projection for
request validation, plan fields, and the configured offer. Keep the exported
environment-based validation helper as the shared input boundary (ADR 0436).


### A668 — Derive the packaged provider runtime boundary (completed in source)

Use the actual copied `provider_runtime/` directory as the packaging test's
module inventory. Apply the forbidden-service dependency guard to every Python
module and remove the manually maintained partial module list (ADR 0437).


### A670 — Separate Kaggle output capture from lifecycle (completed in source)

Move bounded output retrieval, checkpoint/result validation, result projection,
and optional Hugging Face artifact publication into one cohesive
`KaggleResultCapture` module. Preserve `KaggleBackend.capture(handle)` and its
provider lifecycle semantics; enforce the delegation boundary in an
architecture test and verify the deterministic private artifact bundle (ADR
0439).


### A671 — Refresh vulnerable filelock lock (completed in source)

Update the exact locked `filelock` dependency to a release containing the
upstream security fixes; keep the rest of the lock unchanged and rerun the
repository dependency audit and Python tests.


### A672 — Isolate ZeroGPU completion receipt delivery (completed in source)

Move fixed-endpoint receipt validation, canonical request construction,
bounded transient retry, and redirect rejection out of the Hugging Face Space
lifecycle backend into one cohesive provider-runtime module. Preserve existing
lifecycle entry points and callback ordering; cover the security boundary and
packaged runtime in CI (ADR 0440).


### A673 — Isolate Kaggle source reconciliation (completed in source)

Move exact provider-version download, temporary-tree validation, staged-source
comparison, and security-sensitive metadata projection out of
`KaggleBackend`. Preserve the no-resubmit lifecycle and existing reconciliation
entry point; test drift rejection and temporary cleanup, and enforce the
delegation boundary (ADR 0441).


### A674 — Isolate Kaggle Kernel staging (completed in source)

Move registered manifest validation, trusted per-run stage resolution,
provenance and bundle-digest checks, and private Kernel metadata construction
to one cohesive staging owner. Preserve the backend prepare entry point and
ensure candidate validation consumes the same manifest authority. Keep source
materialization and provider submission outside the staging module (ADR 0442).


### A675 — Keep architecture reproduction commands executable (completed in source)

Replace removed package-boundary test references in the architecture map with
the current import-graph, Gateway architecture, graph-count suites, and shared
AST graph builder. Add a documentation contract that rejects nonexistent
pytest targets and stale builder references in the structural inventory guide.


### A676 — Align Kaggle result-capture test ownership (completed in source)

Move Kaggle result validation and private artifact publication cases into a
focused test module matching `KaggleResultCapture`. Share only the runner and
run/handle setup used by both test owners, and keep both modules assigned once
in provider-runtime CI (ADR 0443).


### A677 — Remove stale imports from split local-OAuth tests (completed in source)

Remove imports no longer used after OAuth refresh and registration coverage was
split across focused test modules. Keep each module's concrete test dependencies
local, and verify the three test owners still pass together.


### A678 — Give RunPod v2 lifecycle test builders one owner (completed in source)

Share the identical image, network-volume, offline S3 transport, digest, and
completion-secret fixtures across the v2 protocol and lifecycle suites in
`runpod_v2_test_support.py`. Keep completion launch builders separate where
the v2 and v3 key IDs differ; leave RunPod v1 fixtures with their distinct
repository and volume identities. Enforce fixture ownership and key-version
identity in the RunPod architecture tests (ADR 0444).


### A679 — Give RunPod REST client tests one response fake owner (completed in source)

Move the identical context-managed JSON and raw-byte response fakes out of the
RunPod v1 and v2 HTTP-client tests into `runpod_http_test_support.py`. Keep both
version-specific request/response contract suites focused on their protocol
assertions and enforce the shared fake owner in RunPod architecture tests
(ADR 0445).


### A680 — Share RunPod log challenge and marker fixtures (completed in source)

Move the identical signed challenge, base64url marker encoder, and
log-specific test identity values used by normal and malformed log-result
suites to `runpod_log_result_test_support.py`. Keep the workload identity and
payload owner shared with S3 result tests (A681). Enforce the log fixture owner
in RunPod architecture tests (ADR 0446).


### A681 — Share RunPod training-result test payload across transports (completed in source)

Give the identical synthetic training-result payload and its source/workload
identity one owner used by both RunPod log parsing and network-volume artifact
retrieval tests. Keep transport-specific completion challenges, signatures,
and malformed-input cases at their own test boundaries. Enforce the shared
payload and identity owner in RunPod architecture tests (ADR 0447).


### A682 — Share the approved RunPod plan test fixture (completed in source)

Move the identical synthetic approved RunPod plan builder from execution-plan
persistence, provider-adapter contract, and result tests into
`runpod_approved_plan_test_support.py`. Preserve each suite's contract-specific
assertions and keep the different result-capture plan fixture separate.
Enforce one owner in RunPod architecture tests (ADR 0448).


### A683 — Refresh architecture-map source provenance (completed in source)

Bind runtime graph and module-size observations to the exact current PR #74
source candidate. Reproduce Python core, Gateway, Modal, and Sites Worker graph
counts with repository-owned architecture scanners; refresh the stale Sites
composition-root size. Keep source snapshot provenance distinct from hosted
deployment evidence (ADR 0449).


### A684 — Preserve stable product source in architecture map (completed in source)

Keep the Project Status product-source pointer and the exact measured PR
candidate snapshot together in the repository map, with distinct meanings.
Retain the status contract that checks the stable pointer (ADR 0450).


### A685 — Complete RunPod lifecycle fixture ownership (completed in source)

Move the general lifecycle suite to the existing approved RunPod plan owner
and share the identical submission receipt builder used by lifecycle and
result suites. Extend the architecture contract to cover all consumers and
preserve domain-specific lifecycle and result assertions (ADR 0451).


### A686 — Share RunPod pricing evidence fixture (completed in source)

Move the identical verified RunPod pricing evidence fixture from the execution
and pricing suites to `runpod_pricing_test_support.py`. Keep test-specific
validation at each boundary and guard the single owner (ADR 0452).


### A687 — Enforce the reusable-core host import boundary (completed in source)

Use the shared root-aware Python AST scanner to reject Gateway, Sites host,
and provider-runtime imports from the reusable core, including detectable
literal dynamic loaders. Remove the less capable duplicate static-only import
scanner and retain the workload import boundary (ADR 0453).


### A688 — Give experiment preparation a use-case owner (completed in source)

Move registered-workload source, runtime, cost, provider-evidence, immutable
image, local CPU admission, worker-registration, artifact-storage, and
idempotent persistence checks out of the ChatGPT tool dispatcher into one
preparation use case. Keep input/output models, the response summary
vocabulary, and public tool dispatch contract stable; enforce the
dispatcher-to-use-case boundary (ADR 0454).


### A690 — Give the owner-scoped experiment list a read-model owner (completed in source)

Move list input validation, owner-bound filtering, stable ordering, opaque
cursor encoding/decoding, and page construction out of the general experiment
tool dispatcher into one list read model. Preserve response fields, query
semantics, and external tool names; enforce dispatcher-to-read-model ownership
(ADR 0455).


### A691 — Give run lifecycle responses a use-case owner (completed in source)

Move status, result, and cancellation response construction and the shared
run-state read into `experiment_run_api.py`. Preserve owner-scoped service
calls, cleanup reporting, bounded logs, simulation/result omission handling,
response fields, and public tool names. Keep artifact reads with their existing
artifact-specific implementation; enforce the dispatcher boundary (ADR 0456).


### A692 — Give artifact retrieval a use-case owner (completed in source)

Move artifact input validation, owner authorization, terminal and cleanup
gates, manifest and expiry checks, checksum-verified bounded reads, and response
projection into `experiment_artifact_api.py`. Preserve the public tool and
error contract; enforce the dispatcher boundary (ADR 0457).


### A693 — Give experiment submission its exact-plan gate owner (completed in source)

Move owner authorization, persisted-plan loading, current evidence and
admission revalidation, provider capability gates, concurrency enforcement,
and atomic queue-slot reservation from `ExperimentService.submit` into
`experiment_submission.py`. Preserve the `ExperimentService.submit` entry
point, error vocabulary, idempotent queued behavior, and one-slot transition
(ADR 0458).


### A694 — Give selected-plan admission its validation owner (completed in source)

Move candidate-bound GPU validation, private artifact ownership proof, and
operator-local CPU admission validation into `experiment_plan_admission.py`.
Keep shared idempotent row creation and capacity reservation in
`ExperimentService._persist_prepared_run`; preserve the service entry points
and public behavior (ADR 0459).


### A695 — Separate worker heartbeat from the legacy list projection (completed in source)

Give the paginated experiment read model a dedicated owner-scoped heartbeat
read. Do not load or re-project the legacy latest-50 list merely to include
`worker_last_seen_at`; preserve both list contracts (ADR 0460).


### A696 — Give GPU and local CPU preparation distinct policy owners (completed in source)

Keep common authentication, idempotent replay, source identity checks, and
dispatch in `experiment_prepare.py`. Give GPU evidence and immutable-image
admission to `experiment_gpu_prepare.py`, and local CPU policy/resource gates
to `experiment_local_cpu_prepare.py`; preserve public contracts (ADR 0461).


### A697 — Share local CPU plan construction and admission evaluation (completed in source)

Make capabilities and requested local CPU preparation use the same
`admission.evaluate_local_cpu_plan` authority. Keep readiness reporting,
resource checks, and request persistence in their respective use cases (ADR
0462).


### A698 — Use verified run state in the cursor-paginated list (completed in source)

Project each list row through the same candidate-result integrity verifier as
individual run reads. Apply state filters to the verified state and account
for corrupted persisted successes in the failed filter (ADR 0463).


### A699 — Make experiment-list pagination explicit to agents (completed in source)

When a cursor remains, expose `experiment_list` as the next allowed action and
tell the agent to carry the cursor with unchanged filters. Explain empty pages
that still have a next cursor (ADR 0464).


### A700 — Guide Sites agents through experiment-list pagination (completed in source)

Document the Sites list tool's cursor continuation rule and the possibility of
an empty page with more results. Preserve its response and storage contracts;
cover the instruction in the MCP description test (ADR 0465).


### A701 — Split Gateway test-structure and fixture-ownership guards (completed in source)

Separate test collection/CI assignment checks from cross-suite fixture
ownership checks in Gateway's mixed test-contract suite. Keep every assertion,
assign both focused modules to the existing API-contract CI job, and retain
architecture guards for unique names and exact manifest membership (ADR 0466).


### A702 — Reuse the canonical lifecycle projection for idempotent training prepare (completed in source)

Use the shared persisted-run projection when `training_prepare` replays an
existing idempotency key. Return the actual terminal/cleanup state, avoid stale
dispatching claims and authorization guidance, and enforce this consumer in
the projection ownership guard (ADR 0467).


### A703 — Remove the Modal environment scanner's parser-specific exception (completed in source)

Read owner-training numeric settings directly by their literal environment
names, with numeric parsing operating on values rather than setting names.
Remove the AST scanner's special-case knowledge of the local `integer()`
helper so the declarative ownership contract is enforced through the same
literal-read path as other Modal settings (ADR 0468).


### A704 — Share terminal owner-training output reads (completed in source)

Use one Modal lifecycle helper to enforce success/output availability and
retrieve checkpoint or artifact chunks for both newly observed and persisted
terminal results. Keep evidence acquisition and cleanup validation in their
current owners (ADR 0469).


### A705 — Centralize confirmed owner-training terminal persistence (completed in source)

Route cleanup-confirmed terminal writes from staging cancellation, provider
cancellation, and provider inspection through one Modal lifecycle boundary.
Require a generated terminal state and confirmed cleanup; constrain
cancellation paths to `cancelled` (ADR 0470).


### A706 — Unify owner-training profile integer parsing (completed in source)

Use one bounded decimal parser for Modal owner-training configuration and
readiness. Preserve string-only environment inputs and exact-integer support
only for the normalized readiness projection (ADR 0471).


### A707 — Give fixed-provider observation one lifecycle owner (completed in source)

Move provider status/result observation, cancellation, cleanup verification,
and public response projection out of `ProviderAdapter` into
`provider_adapter_observation.py`. Keep tool dispatch in `ProviderAdapter`
and preserve the existing backend, cleanup, and MCP envelope contracts. Guard
the single owner with an architecture test (ADR 0472).


### A708 — Give Gateway terminal result normalization one pure owner (completed in source)

Move terminal result schema validation, run identity binding, success evidence
checks, and output-size bounding out of `Worker` into
`worker_terminal_record.normalize_terminal_record`. Keep persistence and
provider lease cleanup in their current owners; have recovery call the same
normalizer directly. Guard the single owner and call sites (ADR 0473).


### A709 — Give missing-backend failure records one result-contract owner (completed in source)

Move pure construction of the version-appropriate missing-backend failure
record out of `Worker` into `worker_terminal_record.py`. Migrate submission and
recovery to call that owner directly, and keep schema-version validation at
its existing shared-core owner. Enforce the call sites and owner in
architecture tests (ADR 0474).


### A710 — Keep local workload admission revalidation in submission (completed in source)

Move current-registry revalidation from a private `Worker` method into
`worker_submission.py`, where the check gates provider submission. Remove the
now-unneeded Worker imports and guard the sole owner/call site (ADR 0475).


### A711 — Reuse one SQL/JSON-null predicate (completed in source)

Remove the duplicate SQL NULL/JSON null predicate from `store.py`; use the
shared `sql_expressions.is_sql_or_json_null` owner from submission and
recovery. Preserve query behavior and enforce the unique owner/callers
(ADR 0476).


### A712 — Expose prepared-run persistence as an explicit service API (completed in source)

Rename the sole prepared-run persistence method from private
`_persist_prepared_run` to `persist_prepared_run` and migrate prepare routes.
Keep idempotency, capacity locking, and insertion in the same owner; update
the delegation architecture guard (ADR 0477).


### A713 — Route public run projections through one service API (completed in source)

Rename `_public_run` to `public_run`; migrate list and submission consumers to
the service wrapper that injects settings and clock. Keep candidate-integrity
verification in the existing `run_public_view` owner and enforce the single
projection path (ADR 0478).


### A714 — Name the provider-observation encoding contract (completed in source)

Rename private `_canonical` in `provider_evidence.py` to
`canonical_observation_bytes`; migrate signing, verification, storage reads and
writes, and fixtures. Enforce that provider-observation storage uses the one
bounded evidence encoder (ADR 0479).


### A715 — Enforce module-local Gateway private helpers (completed in source)

Add one architecture scan that rejects cross-module private imports and
private calls through other objects. Keep the intentional copied provider
runtime loader import as the sole documented exception (ADR 0480).


### A716 — Cover package-qualified Gateway private imports (completed in source)

Extend the module-local private import guard to reject package-qualified
`gpu_gateway` imports as well as relative imports. Keep the exact provider
runtime loader exception and exercise both paths with source fixtures (ADR
0481).


### A717 — Avoid cross-module private attribute reads (completed in source)

Replace Gateway's direct read of `CostBreakdown.__dataclass_fields__` with the
public `dataclasses.fields()` API. Extend the private-boundary guard to cover
attribute reads as well as method calls and verify local `self`/`super()`
helpers remain allowed (ADR 0482).


### A718 — Give Python core the same private-API boundary and shared result owners (completed in source)

Use one AST guard for Python core and Gateway cross-module private APIs. Move
RunPod's shared authenticated result parsing, identity/schema validation, and
immutable projection out of the log collector into a contract module used by
both log and Network Volume collectors. Move Enum/Decimal/collection
JSON-shape conversion to `canonical_json.py`, and use public dataclass
reflection consistently. Preserve provider-specific transport and error
boundaries (ADR 0483).


### A719 — Enforce the canonical domain JSON conversion owner (completed in source)

Guard that `canonical_json.py` uniquely defines `json_compatible_value`, that
`WorkloadRequirements.to_dict()` and `CapabilityEvidence.to_dict()` call it,
and that the retired `_json_value` helper has no remaining references (ADR
0484).


### A720 — Isolate the Project Checks receipt trust boundary (completed in source)

Move rejection primitives and strict public-receipt reconstruction out of the
Project Checks orchestration runner into `project_control.errors` and
`project_control.receipt`. Keep artifacts from owner-selected code untrusted,
reconstruct the exact public schema, and guard unique ownership plus runner
delegation (ADR 0485).


### A721 — Use the canonical UTC codec in Project Checks (completed in source)

Route the live GitHub comment timestamp through `gpu_control.utc_timestamp`,
preserve the existing bounded rejection code, and include the Project Checks
runner in the unique timestamp-codec architecture guard. Cover malformed,
naive, and non-UTC values (ADR 0486).


### A722 — Give Project Checks transport and JSON one owner each (completed in source)

Extract the fixed-origin bounded GitHub API transport and Project Checks JSON
error normalization from the runner. Migrate production callers and tests,
remove the old inline definitions, and guard unique ownership and delegation
(ADR 0487).


### A723 — Isolate registered Project Checks source staging (completed in source)

Move repository identity, immutable commit and blob verification, registered
path validation, and fresh-tree staging into `project_control.source`. Keep the
API dependency injectable for offline tests, migrate callers, and guard the
single owner/delegation (ADR 0488).


### A724 — Isolate Project Checks command admission (completed in source)

Move command parsing, event/owner validation, and live comment revalidation
into `project_control.command`. Keep JSON, transport, and timestamp policy in
their established owners; update the environment inventory and enforce
delegation without runner aliases (ADR 0489).


### A725 — Isolate trusted Project Checks container execution (completed in source)

Move environment scrubbing, trusted image build, bounded process I/O, container
limits, output validation, and cleanup to `project_control.execution`. Retain
the shared core hardening policy and JSON decoder; migrate tests and inventory,
then enforce unique ownership and delegation (ADR 0490).


### A726 — Isolate sanitized Project Checks publication (completed in source)

Move artifact receipt reconstruction, Markdown-safe bounded rendering, and
GitHub comment creation into `project_control.publisher`. Keep scoped token
retrieval in the trusted reporter entrypoint, use the canonical receipt and
transport owners, and verify publication failures without retaining runner
aliases (ADR 0491).


### A727 — Isolate Project Checks execution workflow (completed in source)

Move execute-mode orchestration and bounded report persistence out of the CLI
entrypoint into `project_control.workflow`. Inject verification, source staging,
and trusted execution for offline lifecycle tests. Keep runner mode dispatch as
the composition root and enforce one workflow owner (ADR 0492).


### A728 — Guard the Project Checks runtime module graph (completed in source)

Measure runtime imports separately from tests, enforce acyclic dependencies,
keep reusable `gpu_control` independent from `project_control`, prevent
Project Checks modules at any depth from importing Gateway, Sites, or
provider-runtime modules, and enforce module-local private APIs. Record and
guard the graph size in the repository map (ADR 0493).


### A731 — Check Project Checks architecture recursively (completed in source)

Extend host-dependency and private-API checks to nested runtime modules so a
future package split cannot bypass the current top-level-only rule (ADR 0493).


### A732 — Remove the inert Project Checks provider gate (completed in source)

Delete the unused `demo_submission_only` module/test and enforce the actual
provider boundary by rejecting imports of `gpu_control.providers` from
Project Checks runtime modules, including literal dynamic imports. Extend
prefix matching in the shared import scanner and preserve other consumers
(ADR 0495).


### A733 — Split Gateway architecture tests by protected boundary (completed in source)

Replace the broad Gateway architecture test module with focused worker lifecycle,
contract ownership, and private API boundary suites. Preserve all existing
assertions and names, keep root CI discovery intact, and update the structural
reproduction commands (ADR 0496).


### A734 — Split RunPod source guards from fixture ownership guards (completed in source)

Keep provider API/lifecycle and source architecture checks in the RunPod
architecture suite; move checks that police shared test-fixture ownership into
their own independently runnable suite. Preserve every test assertion and
normal pytest discovery (ADR 0497).


### A735 — Bind Project Checks run identity at admission (completed in source)

Have command admission return the immutable source request and validated
GitHub run identity together, including the single receipt base. The runner
must consume that value instead of rereading validated SHA/run-ID environment
fields while composing execution and publication (ADR 0498).


### A736 — Split Project Checks tests by protected responsibility (completed in source)

Split the mixed Project Checks test module into admission/source,
execution/workflow, receipt/publication, and architecture-ownership suites.
Preserve all 26 test bodies and root unittest discovery; put shared fixtures in
a test-only support module (ADR 0499).


### A737 — Remove the shadowed RunPod lease completion method (completed in source)

`RunPodAccountLeaseCoordinator` defined `finish_pre_submission_abort` twice;
Python silently replaced the first definition with the second. Keep the later,
more complete definition and add a source-structure regression check requiring
exactly one method. Confirmed there are no other duplicate class method names
in Python core, Gateway runtime, or Project Checks runtime (ADR 0500).


### A729 — Keep recent architecture decisions indexed (completed in source)

Link the twelve newest numbered ADRs from the architecture index and guard
that discovery window so new decisions cannot silently become unindexed
(ADR 0494).
