# Architecture and product-fitness backlog

**Owner:** repository maintainers  
**Last refreshed:** 2026-11-30
**Scope:** make an ordinary ChatGPT request reliably run an authorized
owner-selected experiment on a compatible external compute provider, then
return verified results, while reducing architectural ambiguity.

This backlog is a task pool, not authorization to enable paid compute, change
provider accounts, deploy production, or remove externally used interfaces.
Current mode is `parked` in `policies/repository-state.yaml`.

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

## Active architecture cleanup

- **A84 — Keep current release status separate from architecture history:**
  implemented in the current documentation batch. The opening `STATUS.md`
  section now contains only the current PR/source, validated architecture
  evidence, review gates, last checked live-state date, and release work. Per-
  batch architecture evidence remains in `refactoring-progress.md`; dated
  product snapshots remain explicitly historical.
- **A83 — Give HTTP JSON syntax and UTF-8 decoding one owner:** implementation
  is in the current source batch. Request and response body readers share
  `json_codec.js` for strict UTF-8 decoding and JSON syntax parsing. Their
  byte limits, cancellation behavior, object-shape checks, and public errors
  remain at their transport/domain boundaries. A source guard protects this
  ownership.
- **A82 — Give bounded Sites provider JSON responses one decoder:** implemented
  in the current source batch. Modal, RunPod, and authenticated provider-adapter
  clients share strict UTF-8 decoding and top-level object checks after the
  common byte-limited response reader. Each caller retains its size, timeout,
  cancellation and stable error-code contract; a source guard prevents the
  three call sites from reintroducing local decoders.
- **A81 — Share bounded JSON decoding across RunPod API versions:** implemented
  in the current source batch. The v1 array-response and v2 object-response
  contracts use the common byte decoder for UTF-8, JSON syntax, and duplicate
  keys; version-specific response shapes, error detail handling, and secret
  redaction remain local.
- **A80 — Share bounded JSON object decoding for authenticated result bytes:**
  implemented in the current source batch. RunPod log results and Orbitune
  acceptance now use `gpu_control.json_object` for UTF-8 decoding, duplicate
  key rejection, and object-shape validation. Existing marker bounds,
  signatures, schemas and domain errors remain unchanged; the architecture
  guard now covers these byte-oriented contracts too.
- **A79 — Give Python UTC timestamp syntax one owner:** implemented in the
  current source batch. `gpu_control.utc_timestamp` now owns ISO parsing, UTC
  validation/normalization, and canonical `Z` formatting for core and RunPod
  callers. Gateway uses the same formatter and generic ISO parser for Docker
  epoch conversion. Domain error messages and whitespace rules remain at their
  existing boundaries; an AST guard prevents duplicate codec implementations.
- **A78 — Bound approved execution-plan JSON input:** completed in the current
  source follow-up. The shared JSON object decoder now enforces a 64 KiB ceiling
  for approved plans; exact keys and field-length limits keep valid plans well
  below the cap. A regression test rejects oversized input before parsing.
- **A77 — Give persisted control-plane JSON decoding one owner:** completed in
  the current source batch. `gpu_control.json_object` owns duplicate-key
  rejection and bounded object decoding for plans, lifecycle records, result
  manifests, and provider captures. Each domain retains its error type and
  payload ceiling. ADR 0030 records the boundary and AST guard.
- **A76 — Give RunPod evidence timestamps one owner:** completed in the current
  source batch. `providers/runpod_time.py` owns UTC validation, ISO parsing and
  `Z` formatting for RunPod evidence while each contract retains its error
  wording. ADR 0029 records the owner and guard scope.
- **A75 — Give Gateway errors and OAuth schema explicit owners; enforce a
  complete implementation graph:** source completed in the current batch.
  `errors.py` owns `GatewayError`, `oauth_schema.py` owns OAuth tables, and
  Gateway modules are acyclic under the package-boundary graph. A75 validation
  and review state are in `refactoring-progress.md`; ADR 0028 records the
  compatibility and migration constraints.
- **A74 — Separate provider contracts, adapters, and worker composition:**
  completed in the current source batch. Shared provider data/protocols now
  live in `backend_contracts.py`; `backend_factory.py` composes registry
  implementations. Local container execution no longer imports through the
  adapter implementation module, and the Gateway worker depends on the narrow
  contracts plus factory. Static package-boundary assertions protect these
  dependency directions. ADR 0027 records the boundary.
- **A73 — Put provider contract errors in the contract owner and guard core
  import cycles:** completed in the current source batch. `providers/base.py`
  owns `ProviderContractError`; `controller.py` re-exports the same object for
  compatibility, and `finalization.py` imports from the contract owner. A
  package-boundary test guards explicit runtime imports among reusable core
  implementation modules. Its scope excludes `__init__.py` aggregators and
  `TYPE_CHECKING` imports; Gateway is not yet covered by this Python graph
  check.
- **A72 — Reuse provider configuration snapshots in Capabilities:** completed
  in the current source batch. Modal CPU and RunPod configuration are parsed
  once per response and shared between route readiness and workload details.
- **A71 — Remove the unused RunPod readiness facade:** completed in the
  current source batch. After capability projection and provider construction
  moved to `inspectRunpodConfiguration`, no production caller used
  `runpodConfigured`; its tests now assert the owning configuration result
  directly.
- **A70 — Configuration ownership checks cover common access syntax:**
  completed in the current source batch. The Worker architecture guard now
  rejects protected bindings read through dot access, optional chaining,
  string-literal bracket access, or direct destructuring from `env`.
- **A69 — RunPod selected transport is authoritative:** completed in the
  current source batch. One configuration inspection now determines the
  selected direct/relay path, adapter readiness, and provider profile. An
  explicitly selected but unavailable relay no longer appears configured
  merely because a direct API key is also present.
- **A13 — RunPod profile has one parser:** completed in the current PR batch.
  `runpod_configuration.js` validates and normalizes the immutable image,
  endpoint, GPU, maximum price, pool, source SHA and transport availability.
  Provider readiness, planning, capability projection and pre-submit offer
  construction consume that profile. Direct API-key access remains confined
  to the provider transport boundary, and a static architecture check prevents
  consumers from reading profile bindings independently.
- **A14 — Colab connection tools pass the entrypoint contract:** completed in
  the current batch. The four advertised zero-argument Colab account tools
  were absent from the common runtime argument validator, so MCP calls failed
  with `INVALID_ARGUMENTS` before reaching their handlers. The contract test
  now checks advertisement, accepted empty input, and rejected extra input;
  an authenticated Worker-level test verifies the routes remain owner-scoped
  and fail closed when OAuth is not configured.
- **A15 — Separate training argument ownership:** completed in this batch.
  The central
  MCP argument router owns provider/workload dispatch; the training module
  owns MAP defaults, registration validation and training-specific bounds.
  Existing imports remain compatible while the training contract moves behind
  that boundary.
- **A16 — One Colab execution-bounds authority:** completed in this batch.
  `google_colab_execution_limits.js` owns the maximum runtime, per-file and
  aggregate artifact sizes, receipt size, and artifact count. Plan validation,
  generated runtime code, artifact retrieval, and receipt validation consume
  the same values. The separate 24 KiB MCP artifact response chunk limit is
  owned by `artifact_transfer_policy.js` and shared with artifact schemas and
  validators. Provider API request/response limits remain separate because
  they bound different trust and transport surfaces.
- **A17 — One Modal GPU admission interpretation:** completed in this batch.
  Capability projection and delegated submit both consume
  `modal_gpu_policy.js`; the Worker architecture check rejects direct reads of
  the admission binding elsewhere.
- **A18 — One delegated-list state projection:** completed in this batch.
  Delegated run state is computed once in the list query, then the projected
  value drives both state filtering and the public list row. Filtering remains
  before limit/cursor pagination.
- **A19 — Keep Modal GPU account constraints out of tool dispatch:** completed
  in this batch. The fixed T4 and $30.00 account evidence constraints now live
  beside Modal GPU admission policy; the MCP composition layer only forwards
  the provider evidence operation.
- **A20 — Give Colab artifacts one lifecycle owner:** completed in this batch.
  Artifact download, D1 index persistence, owner-scoped retrieval and chunk
  encoding now live outside Colab run-state transitions. Raw R2 reads/writes
  remain in the established artifact storage boundary; the public artifact
  chunk limit has one owner across MCP schema and validators.
- **A21 — Make RunPod's cost semantics honest:** source contract completed in
  this batch. Its estimate
  includes the documented default initialization window, submitted job TTL,
  and configured idle timeout. The plan explicitly says this is not a hard
  provider billing cap because endpoint overrides and automatic retries are
  not yet bound. Do not describe the Sites reservation as a RunPod charge
  limit. A provider-enforced all-attempt bound remains a release requirement
  before advertising a maximum RunPod spend.
- **A22 — One RunPod runtime and estimate policy:** completed in this batch.
  `runpod_execution_policy.js` is the authority for workload execution time,
  per-request execution timeout, job TTL, worker idle timeout, initialization
  assumption, and the estimated billable window. Plan validation/pricing and
  provider request construction now share it.
- **A23 — Intersect GitHub App and user repository permissions:** completed
  in this batch. OAuth setup stores the authenticated user's bounded
  installation repository set; listing and read-token creation require the
  exact repository to also be in that set. OAuth pages are bounded to 25
  repositories so metadata fits the shared response limit. Migration 0041 clears older
  connections lacking this proof. Scope snapshot limitations are recorded in
  [ADR 0014](decisions/0014-github-user-repository-scope.md).
- **A24 — Persist Colab cancellation through cleanup recovery:** completed in
  this batch. Cancellation is recorded before provider deletion; status and
  repeated submit honor the tombstone, retry cleanup, and do not resume code
  execution. Missing operation journals remain uncertain and do not falsely
  claim that no runtime exists.
- **A25 — Route owner-training recovery from the approved plan:** completed
  in this batch. The Modal adapter uses the signed owner-selected execution
  kind when recovering a run without its local submission journal.
- **A26 — Enforce one provider-spending owner:** completed in this batch.
  `mcp_request_auth.js` now fails closed if the deployment allowlist names more
  than one distinct identity, for both ChatGPT Sites and OAuth clients. This
  reflects shared provider credentials and budgets; multiple clients for the
  same owner remain supported. ADR 0015 records the invariant and the separate
  unresolved live Sites-header provenance check.
- **A27 — Finish cancellation and Colab terminal cleanup recovery:** completed
  in the current local batch. Modal cleanup reconciliation verifies both
  deterministic Sandbox names are absent before deleting run data, including
  recovery when the journal has no handle. Colab turns missing or invalid
  metrics after an exit-zero workload into a failed receipt so runtime cleanup
  proceeds. Focused and full local validation passed; code is pushed at
  `487ad1b`, with exact-head CI and review pending. No live provider action
  occurred.
- **A28 — Bound unauthenticated OAuth authorization state:** its initial
  daily-counter implementation was superseded. See A29 and A32 for the current
  reservation-ledger design and outstanding-request limits.
- **A29 — Make OAuth quota rollback exact and reject invalid Colab metrics:**
  completed in this source candidate. Each accepted authorization has its own
  reversible reservation, preserving prior quota use on failed consent
  creation; generated metrics reject non-finite and unsafe numeric values
  before receipt emission.
- **A30 — Keep empty Colab outputs from stranding cleanup:** completed in this
  source candidate. The generated runner excludes zero-byte artifacts and
  verifies the receipt with the production parser.
- **A31 — Verify the public Site owner identity boundary:** an anonymous POST
  forging the configured owner ID returned 401. This is useful boundary
  evidence, but a denial from a genuinely separate signed-in ChatGPT account
  and revocation behavior remain unverified.
- **A32 — Bound outstanding public OAuth consent work:** completed in this
  source candidate. Migration `0045` replaces persistent daily counters with
  atomic limits on unconsumed, unexpired consent requests; completed requests
  release capacity and abandoned requests expire after ten minutes. Migrations
  `0043` and `0044` are superseded in this candidate; verify the forward path
  before production.
- **A33 — Give owner OAuth protocols one Base64URL byte codec:** completed in
  this source candidate. GitHub App OAuth, MCP OAuth and Colab connection use
  `worker/base64url.js` for the shared alphabet/padding contract. Domain
  modules keep their protocol validation and public errors; an architecture
  guard prevents inline alphabet-conversion copies from returning.
- **A34 — Keep MCP OAuth presentation in the shared route boundary:**
  completed in this source candidate. OAuth state/domain code returns consent
  data; `mcp_oauth_routes.js` renders it with the Worker's shared HTML renderer
  so CSP, frame, cache and content-type policy have one owner. Escaping and the
  one-time CSRF cookie remain explicit at the HTTP boundary.
- **A35 — Keep source, live client contract, and release evidence distinct:**
  completed in this documentation batch. The current ChatGPT tool inputs,
  public anonymous response, paid-route status, PR head, and remaining
  cross-account uncertainty are recorded separately; the repository map's
  measured line counts and graph size now identify the same source checkpoint.
- **A36 — Expose unverified OAuth code destinations before owner consent:**
  source fix completed in this batch. Dynamic client names are not trusted
  identity; consent now displays the registered redirect origin as unverified
  and warns that it receives the authorization code. Exact-head Security
  Review must confirm the finding is closed before protected merge.
- **A37 — Keep training cleanup state authoritative:** completed in this batch.
  Provider execution terminality no longer projects as a completed training run
  before cleanup is confirmed. The same run remains `cleanup_pending`, only
  status reconciliation is offered, and result metadata is not persisted.
- **A38 — Verify the owner-only live identity boundary:** partially verified.
  The live Sites record is `public`, has one explicitly allowed account and
  zero external visitors. Authenticated ChatGPT capabilities reports one
  allowed owner and the current owner authorized. A direct unauthenticated
  `tools/list` POST carrying the actual owner account ID in
  `oai-authenticated-user-id` returned HTTP 403 before MCP data was returned.
  This demonstrates that copying the owner ID into an anonymous request does
  not authenticate it. Denial from a genuinely separate signed-in ChatGPT
  account and post-revocation behavior remain unverified; do not claim full
  cross-account acceptance until those checks pass.
- **A39 — Cancel owner-held prepared plans:** completed in this batch.
  `experiment_cancel` now atomically reserves a terminal cancellation row and
  expires only a still-prepared plan. It re-reads the owner-bound run after the
  D1 batch so a submit that won the race follows the existing provider
  cancellation path. Prepared-plan cancellation does not call a provider or
  allocate compute. SQLite-backed tests verify same-owner idempotency and
  cross-owner denial. Validation evidence is recorded in the dated progress
  log and the current source/release checkpoint.
- **A40 — Linearize RunPod cancel against provider creation:** completed in
  this batch. A RunPod run cancelled while queued becomes terminal before
  account-lease reservation. Submission rechecks that tombstone after its D1
  batch, and uses a compare-and-set cancellation checkpoint after pre-submit
  checks. Cancellation observed before the submit claim releases the unused
  per-run reservation and never calls RunPod. If the submit claim wins first,
  cancellation is reported as in-flight and same-run reconciliation must
  confirm whether a provider resource was created and cleaned up. A terminal
  `not_submitted` receipt lets status release an account lease after interruption
  between queue cancellation and submit recovery. SQLite-backed races cover cancellation after budget reservation,
  after queued-run creation, and during pre-submit checks.
- **A41 — Hide provider result references until cleanup is confirmed:** fixed
  in source. A recorded 2026-11-29 live `training_status` read for four MAP runs
  showed cleanup `unknown`; the older deployed response still included
  checkpoint metadata/provider download location and suggested checkpoint
  retrieval for successful runs. The source now returns only execution and
  cleanup state while cleanup is uncertain, and returns the bounded persisted
  result only after cleanup confirmation. A regression asserts checkpoint,
  artifact, and output fields are absent in this state. This is not a new run
  and does not resolve provider cleanup for the four existing records.
- **A42 — Keep provider budget truth in one capability projection:** fixed in
  source. A recorded 2026-11-29 live capability response nested adapter-owned
  budget fields beside the authoritative Sites budget, allowing contradictory limits and admission
  values to appear together. The Sites response now exposes its own provider
  budget once, labels adapter readiness separately, reports provider budget
  availability independently from a missing/incompatible owner runtime
  profile, and adds `plan_budget_admissible`. Regression coverage injects
  conflicting adapter budget values and verifies they are not surfaced.
- **A43 — Stop repeating GitHub setup checks when Site configuration is absent:**
  implemented in source. `GITHUB_APP_NOT_CONFIGURED`
  returns an empty next-action list and one setup-guide URL; connection
  status,
  start, and repository-list tools report the same actionable setup blocker.
  MCP descriptions, the operator Skill, and the setup guide tell agents not to
  repeat read-only status/start calls that cannot configure server-side
  credentials. Tests cover both a missing App and a partially configured App
  missing its OAuth/encryption settings. Deployment and GitHub App configuration
  remain separate release checks in [Project status](../STATUS.md).
- **A44 — Give Worker reachability one contract owner:** implemented in this
  batch. Packaging and architecture checks now use the same
  `assertWorkerRuntimeReachable` rule, and a synthetic orphan fixture verifies
  its failure message. The current 88-module graph contains no unreachable
  modules.
- **A49 — Use the migrated D1 adapter in Colab lifecycle tests:** completed in
  this batch. The lifecycle integration suite now shares the ordered full
  migration schema and transactional SQLite D1 adapter used by adjacent
  provider/store tests; its provider recovery behavior and domain assertions
  remain local.
- **A50 — Use one migrated D1 adapter in GitHub and MCP OAuth tests:** completed
  in this batch. The suites now exercise the ordered current schema through
  the shared adapter, retaining OAuth-specific setup and security assertions.
- **A51 — Use the shared D1 adapter in Colab connection and submit authorization
  tests:** completed in this batch. Their focused OAuth and one-use plan
  authorization contracts now run against the current migrated schema.
- **A52 — Remove the last Colab MCP client test database wrapper:** completed
  in this batch. The OAuth-backed client contract now uses the same migrated
  D1 fixture.
- **A53 — Complete Sites test database fixture normalization:** completed in
  this batch. The remaining read-model and Worker route tests now use the same
  migrated DB adapter; scripted query-result fakes remain for tests that
  intentionally isolate projection behavior.
- **A54 — Guard the shared SQLite fixture boundary:** completed in this batch.
  The architecture check now rejects direct `node:sqlite` imports from Worker
  tests and additional test-support modules.
- **A55 — Split the broad Worker integration suite by contract:** completed in
  this batch. The former 1,873-line `index.test.js` is now five focused suites
  for authentication/capabilities, Modal GPU policy, Modal CPU lifecycle,
  experiment tools, and delegated lifecycle. Shared plan/environment setup has
  one test-support owner; all 38 scenarios remain present. See the progress log
  for exact-head validation. No runtime behavior changed.
- **A56 — Give Modal CPU source and image identity one configuration owner:**
  completed in source. `modal_cpu_configuration.js` validates and normalizes
  the pinned repository, source SHA, registered image digest, and workload
  fingerprint. Planning, capability projection, provider health, submission,
  and result verification consume that profile; a static architecture check
  prevents direct environment reads from returning. Existing external plan and
  result contracts are unchanged. Exact-head CI, Project bridge, and Sites
  provider runtime workflows pass on the current PR head.
- **A57 — Share canonical bytes for signed Gateway authorizations:** completed
  in source. Paid-execution and provider-credit envelopes now use
  `gpu_control.canonical_json` after retaining each domain's strict scalar and
  size checks. The Gateway CI suite now executes both signed-envelope test
  modules, and the root architecture test guards the shared implementation.
  Existing signature bytes passed their contract tests. Codex Security's diff
  scanner could not resolve this linked worktree, so independent security
  review remains outstanding; see the progress log.
- **A58 — Centralize raw Gateway plan and request digests:** completed in
  source. `gpu_control.canonical_json.sha256_digest` now owns the canonical
  JSON-to-hex digest; namespaced core fingerprints derive from the same helper.
  Gateway plan fingerprints and service request hashes consume the raw-hex
  form, preserving persisted formats. A static guard prevents duplicate JSON
  or SHA-256 logic from returning.
- **A59 — Make canonical object-key ordering consistent across runtimes:**
  completed in source. JavaScript's default UTF-16 key sort disagreed with
  Python's Unicode code-point order for supplementary-plane property names.
  The Worker now uses code-point ordering, and the shared Worker/Modal byte
  vectors cover the U+E000/U+10000 boundary. Python core verifies the same
  ordering while retaining its existing ASCII-escaped fingerprint bytes.
  Local Worker, Modal, Python-core, and full Sites checks pass. Exact-head CI
  1191, Project bridge 987, and Sites provider runtime 730 pass.
- **A60 — Keep GitHub App bindings behind one configuration owner:** completed
  in source. MCP OAuth and the shared GitHub callback now consume a checked,
  secret-free OAuth client projection; GitHub tools consume a checked public
  app slug. A Worker architecture rule rejects direct GitHub App binding reads
  outside `github_app_connection.js`. The full Sites suite passes 256/256; the
  89-module Worker graph, build, artifact validation, and `git diff --check`
  pass. Exact-head CI 1193, Project bridge 989, and Sites provider runtime 732
  pass.
- **A61 — Keep provider-adapter bindings behind one configuration owner:**
  completed locally. RunPod consumes a safe adapter status projection from
  `provider_adapter_client.js`, preserving the existing missing-versus-invalid
  error contract. A static architecture rule rejects raw adapter binding reads
  outside that module. The full Sites suite passes 256/256 and the 89-module
  Worker graph remains acyclic. Exact source commit
  `64183011c14203808a0346437ce1252e04185ed3` passes all seven required jobs:
  CI run `46253032189`, Project bridge `46253032085`, and Sites provider
  runtime `46253032072`.
- **A62 — Give authenticated Sites owner IDs one syntax rule:** completed in
  source. GitHub connection, Colab connection and operation storage, training
  authorization, RunPod relay and the adapter client now consume
  `owner_identity.js`; the previous identical predicate existed in six
  implementations. Two focused tests lock accepted and rejected boundaries,
  and the architecture guard prevents copies. The full Sites suite passes
  258/258 and the acyclic/reachable Worker graph has 90 modules. Exact source
  `4785030e0fcbfeb906160cad932b21e478af3f70` passes CI run `46253745341`,
  Project bridge `46253745338`, and Sites provider runtime `46253745339`. ADR
  0017 distinguishes syntax checking from authentication and other identifier
  domains.
- **A63 — Give lowercase hexadecimal syntax one authority:** completed in
  source commit `a73d8ce0a9e8373996de01569272d0e6635a16e0`. `hex.js` now owns
  lowercase-hex validation, fixed byte-length fragments, and anchored schema
  patterns. Runtime validators, composite-format regexes, and MCP schemas use
  those helpers while retaining distinct meanings for run IDs, commits,
  fingerprints, nonces, and digests. The architecture guard rejects copied
  hex character classes. Full Sites tests pass 260/260, the reachable Worker
  graph remains acyclic at 90 modules, and migration, build, artifact, and diff
  checks pass. ADR 0018 records the boundary; exact-head remote checks are
  CI run `46255736318`, Project bridge run `46255736470`, and Sites provider
  runtime run `46255736324` pass.
- **A64 — Make schema hexadecimal length exact at end of input:** completed in
  source commit `c2059985f76330484f288b17b48b43c0fa6baf24`. JavaScript's `$`
  anchor also matches before a final line terminator, so an MCP schema could
  accept a value the runtime byte-length validator rejected. `hex.js` now
  emits an absolute-end assertion and tests reject final LF and CRLF. The full
  260-test Sites suite, 90-module graph check, build, artifact validation, and
  `git diff --check` pass. Exact-head CI run `46256156831`, Project bridge run
  `46256156818`, and Sites provider runtime run `46256156899` pass.
- **A65 — Give R2 artifact binding capability one authority:** completed in
  source commit `9c7e01eb8b2a451fb8dd4971d0d78cfe6d19dd1a`.
  `run_artifacts.js` now owns the `BUCKET` read/write readiness check
  as well as artifact object access. Colab requires that owner to verify both
  read and write operations; Modal CPU configuration checks only write
  capability. The architecture guard rejects direct `BUCKET` references from
  other runtime modules. The full Sites suite passes 261/261, the Worker graph
  remains acyclic and reachable across 90 modules, migration replay, build,
  artifact validation, and `git diff --check` pass. The batch's read-only
  independent review found no concrete regression. The next PR head containing
  this source and its documentation passes exact-head CI run `46257381087`,
  Project bridge run `46257381113`, and Sites provider runtime run `46257381094`.
- **A66 — Give Python control-plane lowercase-hex syntax one authority:**
  completed in source commit `26051b4`. `src/gpu_control/hex.py` owns fixed
  12/32/40/64-digit fragments and patterns, inclusive 12–64 and 32–64 ranges,
  and prefixed SHA-256 patterns used by the reusable core and Gateway.
  Existing validation, Pydantic schemas, and composite image/container formats
  consume those definitions. Public request normalization that intentionally
  accepts uppercase commit SHAs remains separate. A static architecture test
  rejects duplicate lowercase-hex character syntax across both runtime
  packages. Root tests pass 644 with one skipped and five subtests; Gateway
  tests pass 575 with 26 skipped. Exact-head CI run `46258415719`, Project
  bridge run `46258415731`, and Sites provider runtime run `46258415725` all
  pass.
- **A67 — Keep fixed-width hex contracts aligned across runtimes:** completed
  in source commit `85a0f67`. A shared JSON corpus contains valid and invalid
  fixed-width run IDs, commit SHAs, and SHA-256 values, including uppercase,
  non-hex, wrong-length, LF, and CRLF cases. Sites tests check its production
  MCP schemas and Worker validator; Gateway tests check its production
  `ResultV2` Pydantic fields; core tests check the shared Python helper. The
  corpus supplements, rather than replaces, language-specific contract tests.
  Root tests pass 645 with one skipped and five subtests; Gateway tests pass
  576 with 26 skipped; Sites tests pass 262/262. The Worker graph is acyclic
  and reachable across 90 modules; migration replay, build, and artifact
  validation pass. Read-only independent review found no concrete regression.
  PR head `ca4f5cc72f5f5384b69e7ff22716e2344be91b15` passed exact-head CI run
  `46259617755`, Project bridge run `46259617753`, and Sites provider runtime
  run `46259617737`.
- **A68 — Give Google Colab encryption readiness one owner:** completed in
  source commit `56bdbc6`. Both OAuth setup and callback routes now use
  `googleColabConnectionConfigured`, which validates the OAuth callback and
  exact 256-bit token-encryption key. Neither route reads the key directly.
  The Worker architecture guard prevents future raw reads outside
  `google_colab_connection.js`; a route test verifies malformed key settings
  fail before D1 access. The full Sites suite passes 263/263; its 90-module
  graph, D1 migration replay, build, artifact validation, and diff check pass.
  Independent read-only review found no concrete regression. Exact-head checks
  pass: CI run `46260340394`, Project bridge run `46260340401`, and Sites
  provider runtime run `46260340478`. The Codex Security scanner could not start
  because the linked worktree was unresolved.
- **Next:** close the P0 owner-only ChatGPT release path in A0–A2: validate the
  identity boundary with a genuinely separate account, complete required
  exact-head independent security review and protected merge, apply migrations
  and deploy, verify the connected ChatGPT tool schemas use repository/default
  inputs without asking the owner for commit, retry key or internal IDs, then
  prove an owner-selected run and cleanup end to end. Continue provider-boundary
  cleanup only when it does not obscure or postpone those usability and access
  guarantees. Keep authorization, budget, admission, pricing, and
  provider-lifecycle concepts distinct.

## P0 — release truth and runnable ChatGPT path

### A0. Reconcile branch, review, deployment and provider acceptance

- **Evidence:** owner-selected Modal and hosted Colab source paths are present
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
  boundary. Modal and Google Colab have owner-selected source paths; Colab
  connects prepare/submit/status/cancel/artifact/reconcile through the shared
  MCP ledger. Neither source status nor local tests prove deployed readiness
  or a live run. RunPod arbitrary-source follows after Colab; Kaggle/Hugging
  Face remain fixed-workload routes.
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
- **Work:** from a request such as “try training this repository,” discover
  repositories selected in the owner's GitHub App, pin the current default
  commit, inspect the contract, and select only a currently compatible and
  admitted external GPU route. The agent generates and carries internal
  registration/run IDs; it never asks the user to find or provide them. It
  previews bounded defaults, presents the exact destructive MCP confirmation
  once, submits idempotently, polls the same run, retrieves bounded
  metrics/artifacts, and verifies cleanup. Ask only for a missing product
  choice such as repository when the request is ambiguous. Keep missing
  capability explicit; never silently fall back to a different or paid
  provider.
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
  Google Colab source is now integrated through Google's hosted Colab MCP,
  using the owner-bound Google connection and the same Sites plan/run ledger.
  Colab's unknown account-level compute-unit balance, unrestricted runtime
  egress, long-call recovery, and destructive runtime cleanup are represented
  in its plan and lifecycle. Independent security review, production
  configuration/migration and one live acceptance run remain release gates.
  Current CI status is in [Project status](../STATUS.md).
  The official `google-colab-cli` remains a local/CI client for
  compatible authenticated agents; direct CLI jobs do not form a second Sites
  provider route or run ledger. Ordinary PR CI stays offline and does not
  allocate a Colab runtime. After Colab, the same repository contract should
  be proven on RunPod. Kaggle and Hugging Face remain eligible only for
  workloads their current platform adapters can execute; their fixed-workload
  routes do not count as arbitrary-repository support.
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
  provider inspection as execution evidence. RunPod, Colab and Modal use
  different recovery identities and transitions. Missing or conflicting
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
- **Current source inventory (2026-11-28):** `provider_account_leases` and its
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

### A4. Retire or isolate the legacy Gateway service without losing its real callers

- **Evidence:** the user-facing product boundary is Sites; `gateway/app.py`
  labels its FastAPI app a local compatibility entrypoint. The repository still
  contains the FastAPI/OAuth/SQLAlchemy/PostgreSQL API, worker, Compose and
  systemd deployment templates, plus their historical service tests. Current
  `gateway-ci.yml` runs only the Sites-owned provider-runtime contract tests and
  compatibility imports; it does not build or test the Gateway service.
  `.github/workflows/project-checks-ci.yml` uses only `project_control/`.
  The retired comment-to-Gateway bridge had no active workflow and its disabled
  CLI, FastAPI routes, policy and tests have now been removed. These source
  facts do not prove that nobody outside this repository uses the legacy
  package or deployment files.
- **Decision:** do not treat Gateway as a production deployment. Keep its two
  remaining concerns separate: provider-runtime compatibility imports and
  legacy Gateway service code. The Sites transport is named
  `provider_adapter_client.js` because it calls the authenticated Modal provider
  adapter. Historical D1 table names and `GATEWAY_DELEGATION_*` error codes are
  retained for compatibility; they do not imply a runtime dependency on the
  legacy Gateway service.
- **Progress:** the separate Project Checks workflow remains owned by
  `project_control/runner.py`; the retired legacy bridge has been deleted from
  active source while its decision/history note remains in `gateway/COMMENT_BRIDGE.md`.
  The Python control library, Sites-owned provider runtime, and Project Checks
  no longer import the bridge package.
- **Work:** continue inventorying exact service/deployment callers. Remove or
  archive the legacy API/OAuth/store/queue/deploy stack only after its required
  contracts and historical evidence are preserved and the now-unused tests
  and build dependencies are migrated or retired.
- **Done when:** no current doc suggests deploying Gateway for ChatGPT GPU
  Control; CI names the behavior it truly checks; each retained module has a
  caller or an explicit archival reason.

### A5. Make provider capability and cost policy queryable from one contract

- **Evidence:** provider policy and capability semantics appear in Sites
  JavaScript, Python control library, Gateway, registry JSON and prose. Modal
  can be both compute provider and adapter host; these roles differ.
- **Progress (2026-11-28):** the Sites projection now groups Modal CPU and GPU
  compute under one D1 reservation ceiling of $30 per UTC month and $1 per run.
  Migration `0032_modal_compute_budget.sql` carries forward prior CPU, fixed
  GPU and claimed training reservations, then removes the superseded Modal
  route-specific ledgers. Owner-selected and MAP training reserve their exact
  plan ceilings in the same D1 batch as dispatch claim and authorization
  consumption; a failed claim removes the reservation. Existing lane-specific
  limits remain additional ceilings. RunPod remains separate at $1 per run
  with no product monthly cap; Kaggle and Hugging Face remain zero-cost with
  paid fallback disabled. The total is a conservative Sites reservation sum,
  not Modal billing usage or a provider-side charge stop. Modal control-function
  fees, adapter hosting for Kaggle/Hugging Face, external provider costs, and
  usage outside this Sites D1 are excluded. Unit and migration tests pass
  locally; live migration, deployment, and provider acceptance are not done.
  See ADR 0005. Broader provider capability generation, quote freshness and
  workload compatibility remain open.
- **Capability inventory (2026-11-28):** Sites workload capability rows now
  derive common identity, resource, cost, and cleanup fields from the generated
  workload registry. Only the five existing workload IDs are eligible for
  route-specific enablement; additional entries remain visible but disabled
  until explicitly supported. Response order is preserved. This removes a
  duplicate inventory without treating provider configuration as execution
  support. The generated provider catalog now owns route/provider IDs, billing
  class, credit eligibility, adapter hosting and fixed route metadata;
  capability readiness remains dynamic and does not imply execution support.
  **Colab artifact boundary (2026-11-29):** download, D1 index persistence,
  and owner-scoped chunk retrieval now live in
  `worker/google_colab_artifacts.js`. Raw R2 reads/writes stay in the existing
  artifact storage owner. One `artifact_transfer_policy.js` value now owns the
  24 KiB MCP response chunk limit across schemas, validation, and storage, with
  an architecture guard against reintroducing copies. Run-state and provider
  recovery remain in the Colab lifecycle owner.
  **Capability ordering (2026-11-29):** the public capability response order
  is now owned by `workloads/registry.json` as unique `capability_order`
  metadata. Sites no longer repeats the five workload IDs in a presentation
  array; new registry entries are automatically included in their declared
  order. The generator validates that every entry has a unique non-negative
  order. The existing response order is preserved.
- **RunPod admission contract (2026-11-28):** transport verification and
  workload admission now share one `runpodAdmissionBlocker` decision across
  capability projection, plan creation, and submission. The dispatcher no
  longer owns provider admission rules, and the plan boundary blocks before
  D1/provider access when called directly. This does not change current
  admission values or enable the provider.
- **MAP account gate:** ADR 0013 adds a separate L4 Workspace evidence contract
  to prevent the Sites reservation from being mistaken for the actual Modal
  account cap. The candidate rejects a MAP monthly configuration above $1 and
  binds/rechecks the exact account evidence at submit. This evidence remains
  operator-supplied and does not replace verification of the provider-side
  usage limit.
- **Work:** extend the canonical contract only for concrete cross-runtime
  needs: quote/quota freshness, task compatibility, cancellation and cleanup
  evidence. Avoid static catalog fields that no consumer enforces. Generate
  client/server constants where runtime parity is required.
- **Done when:** adding/removing a provider or workload requires one canonical
  definition plus its adapter implementation and acceptance evidence; no
  provider can be advertised just because an adapter host is configured.

### A6. Integrate the hosted Colab API MCP behind Sites

- **Evidence (2026-11-28):** Google's official hosted Colab MCP exposes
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
- **Decision:** GPU Control's owner-bound API/MCP is the one product control
  plane; ChatGPT chat/Work is the primary client, not the only client. ChatGPT,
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
- **Implemented in source (2026-11-28):** owner-bound Google OAuth and
  encrypted refresh credentials; fixed hosted-MCP client; public immutable
  source prepare; shared exact-plan submit; stable runtime/session/execution
  journal; status-driven recovery; owner-scoped cancellation; bounded checksum
  verified R2 artifacts; shared status/result/list/reconcile routes; provider
  catalog and budget semantics. The same MCP contract is available to ChatGPT/
  Work and any authenticated compatible MCP client. Exact submit requires a
  positive-CU attestation; migration `0039` persists the exact-call value in
  the plan authorization row and treats prior records as false.
- **Remaining:** independent security review, production configuration and
  migrations `0034`–`0039`, and one
  owner-authorized bounded GPU run that independently verifies GPU, output
  digests, terminal state, and cleanup.
  No live provider runtime was used by this local validation. The plan
  discloses `network_egress: unrestricted`, unknown account CU/USD cost, no
  automatic top-up or paid fallback, and deletion of only the run-owned
  runtime after artifact collection. No live provider runtime was used in
  source validation. Keep live admission closed until release gates pass.
- **CLI boundary:** `google-colab-cli` can be used directly by an authenticated
  local/CI agent, and its documented `colab run` command is designed for
  ephemeral automation. Such jobs are outside the GPU Control run ledger. A
  client that needs shared history should call the same GPU Control MCP
  lifecycle; do not add a parallel CLI adapter or second run ledger. A Colab
  GPU workflow in GitHub Actions is not authorized by the current `parked`
  policy, which forbids provider-secret references and GPU workflows. Before
  reconsidering it, establish a supported non-interactive identity, ensure the
  exact job is represented in the shared owner/run/budget/cleanup ledger, and
  add an explicit policy exception. Ordinary PR CI must remain offline.
- **Done when:** a compatible MCP client can discover Colab for an owner,
  prepare an owner-selected public repository without manual IDs, submit an
  exact bounded plan, recover the same run, retrieve verified artifacts, and
  confirm cleanup. A separate documented client acceptance and a live bounded
  GPU run are required before advertising this capability as released.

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
- **Progress (2026-11-28):** added a Worker HTTP integration test for protected
  resource and authorization-server discovery, DCR, consent-page creation,
  and rejection of a bearer header at the token endpoint. OAuth module tests
  cover the full local PKCE/owner-binding/token lifecycle. A current-schema
  HTTP integration case now mints real OAuth access tokens for two independent
  clients through the linked GitHub-owner flow, calls the same MCP Worker as
  the ChatGPT identity, and verifies identical tools and owner-filtered run
  history. Revoking one client grant leaves the other usable. This is local
  end-to-end protocol evidence, not a deployed external-client handshake. The
  independent client connection and release check remain gates.

## P2 — reduce module entropy without moving complexity to callers

### A7. Decompose the Sites Worker by domain and narrow tool dispatch

- **Evidence:** `worker/index.js` is the HTTP/MCP composition root and
  `worker/mcp_tool_dispatch.js` routes normalized calls to domain operations.
  Tool schemas, validation, OAuth, owner identity, provider lifecycles, budgets,
  artifact access, and capability projection have dedicated owners. Current
  module-size measurements are dated in the progress log; CI checks the Worker
  import graph for cycles.
- **Work:** inspect the remaining dispatcher branches for policy decisions
  that belong inside provider/domain interfaces. Keep HTTP, MCP transport,
  OAuth, and domain operations separate. Extract a branch only when the new
  interface owns meaningful behavior and reduces change coupling; do not split
  files to meet a line-count target. Inject D1, fetch, clock, and provider ports
  where this enables deterministic isolation without spreading infrastructure
  through callers.
- **Done when:** each domain owns its validation and transitions; routes call a
  small public interface; no circular imports; tools and response contracts stay
  backward compatible; cross-domain regression suite remains green.

**Progress:** owner-selected source inspection/error projection now lives in
`worker/training_inspection.js`; registration, plan, submit, status/cancel and
bounded result routing live in `worker/training_tools.js`. The MAP repository
slug is centralized in `training_source.js`. Historical checkpoints measured
2,333 and 2,175 lines before later lifecycle and transport extractions; the
entrypoint was subsequently reduced to 397 lines and is 147 lines at source
checkpoint `eaf3b678`. Provider-specific Colab OAuth,
external-MCP OAuth, and the shared GitHub owner-proof callbacks now have
dedicated route modules. Stable MCP tool error projection now has its own
contract module. The 2026-11-28 RunPod policy review moved admission decisions
from the MCP dispatcher to a shared provider policy consumed by capability,
plan, and submit domains. Remaining A7 work is to review dispatcher/domain
coupling and retain the current boundary unless a concrete contract can absorb
complexity without duplicating transport behavior.
`experiment_capabilities.owner_selected_training` now advertises the custom
GitHub journey, current connection/adapter/admission gates, no paid fallback,
and the fact that registration IDs are agent-carried internals. Prepare and
status only advertise submit when both admission and the provider adapter are
configured. Training inspection and preview share one owner-runtime config
projection so an admitted profile is not mislabeled as disconnected. Sites and
Modal adapter readiness use the same versioned JSON conformance cases and canonical
profile fingerprint to catch drift in independently validated runtime/quote
bounds before owner-selected runs consume authorization or monthly budget. See
[ADR 0003](decisions/0003-owner-training-profile-readiness.md). The rest of the
  worker/router decomposition remains open. In the latest batch, exact
  environment-bound experiment validators and registered-input normalization
  moved to `worker/experiment_input_contract.js`, reducing the entrypoint by
  211 lines while keeping the existing MCP schemas and runtime behavior.
  Owner-scoped repository token issuance also moved behind the GitHub
  connection module. Runtime cryptographic random generation is now owned by
  `worker/secure_random.js`; OAuth states, authorization challenges, provider
  nonces, idempotency keys, and AES-GCM IVs use that shared bounded contract.
  The Worker architecture check rejects direct `crypto.getRandomValues`
  calls outside that owner module. Canonical byte-to-hex encoding is owned by
  `worker/hex.js` and used for digests, HMACs, artifact IDs and random tokens;
  the same architecture check rejects local byte-to-hex loops.

**Progress (2026-11-28):** immutable training lane limits and MAP defaults now
have one authority in `worker/training_policy.js`; owner-selected Modal runtime
configuration is normalized by `worker/training_runtime_profile.js`. The MCP
and input-contract modules no longer import the training plan orchestrator to
read policy constants. The Worker architecture check now rejects direct
contract-to-plan dependencies. This improves the provider boundary. Owner-
selected Modal and Colab source lanes were merged via PR #70; current
deployment and admission remain release-state questions in
[Project status](../STATUS.md).

**Progress (2026-11-28):** the ordinary custom-repository route is now
The default source-run path is now `experiment_capabilities` →
`training_register` → `training_prepare` → `training_submit`. A user-named,
connected repository goes directly to registration; repository listing is
reserved for ambiguous requests or an unselected repository. Prepare validates
the same immutable manifest and dependency lock as inspection/preview while
also checking the current provider, GPU, runtime, quote and budget. Inspection
and preview remain optional for diagnostics or plan-only requests. This avoids
duplicate source and provider reads in the ordinary run path.

**Progress (2026-11-28):** authenticated MCP tool-to-domain/provider routing
now lives in `worker/mcp_tool_dispatch.js`. `index.js` retains request parsing,
MCP metadata/scope checks, HTTP routing and response envelopes, then passes the
normalized call and bounded submission callbacks to the dispatch interface.
Unused provider/workload imports and constants were removed from the entrypoint.
The Worker graph remains acyclic and all 178 Sites contract tests pass;
`index.js` is now 397 lines. Colab's provider-specific OAuth setup/callback
handlers live in `worker/google_colab_oauth_routes.js`; external MCP discovery,
registration, consent, token and revocation routes live in
`worker/mcp_oauth_routes.js`; GitHub App and MCP client owner proof flows live
in `worker/github_oauth_routes.js`. Stable errors exposed to MCP callers are
mapped in `worker/mcp_tool_errors.js`, keeping provider-internal messages out
of public results. `worker/mcp_protocol.js` owns protocol negotiation, request
metadata/name validation and per-tool OAuth scope selection. These modules
preserve shared HTTP composition contracts. `worker/mcp_tool_result.js` owns
the schema-v2 tool envelope and protocol-version-specific result projection.

**Progress (2026-11-28):** Colab OAuth setup and callback handlers now live in
`worker/google_colab_oauth_routes.js`; `index.js` supplies the shared HTML
renderer and `escapeHtml` helper. The PKCE cookie, callback origin/path check,
state/code validation, response headers, and public messages are preserved.
All 166 Sites tests pass and the runtime graph is acyclic across 59 modules.
Independent security review found no actionable issues. No Google account,
provider, run, credential, deployment, or admission state was touched.

**Progress (2026-11-28):** external MCP OAuth discovery and HTTP flows now live
in `worker/mcp_oauth_routes.js`; `index.js` retains only GitHub OAuth callback
identity proof needed to bind both the GitHub App and MCP-client flows. OAuth
business rules remain in `mcp_oauth.js`; request parsing is reused from the
Worker. Invalid consent submissions now reliably clear their one-time CSRF
cookie (the old four-argument `htmlPage` call silently ignored its cookie
argument). The full 167-test suite passes and the 60-module graph is acyclic.
Independent security review found no actionable issues. No live OAuth,
provider, deployment, or admission action occurred.

**Progress (2026-11-28):** GitHub App setup and the callback shared with
external MCP owner proof now live in `worker/github_oauth_routes.js`. The route
chooses the existing owner-proof flow from its persisted state, while GitHub
installation verification, OAuth exchange, and MCP authorization state remain
in their respective domain modules. The original PKCE cookie separation and
callback/error behavior are preserved. All 169 Sites tests pass; the 61-module
graph is acyclic. Independent security review found no actionable issues. No
GitHub identity, credential, provider, run, deployment, or admission state was
changed.

**Progress (2026-11-28):** MCP version negotiation, header/metadata matching,
resource-name matching and read-versus-execute scope selection now live in
`worker/mcp_protocol.js`. `index.js` receives either a validated protocol
request or a protocol response before tool routing. The existing supported
versions and scope behavior remain unchanged. All 175 Sites tests pass; the
Worker graph is acyclic across 63 modules. Independent security review found
no actionable issues and confirmed validation runs before dispatch.

**Progress (2026-11-28):** schema-v2 tool result normalization and the
protocol-specific MCP success/error result projections now live in
`worker/mcp_tool_result.js`. Domain tools return their values; the result
module applies the canonical envelope, preserves the 2025-03-26 text-only
compatibility behavior, adds structured content for later versions and the
current protocol's completion metadata, and formats only sanitized error
codes. All 178 Sites tests pass; the Worker graph is acyclic across 64 modules.
Independent security review found no actionable issues. No external service,
provider, or deployment was contacted.

**Progress (2026-11-28):** stable MCP tool error projection now lives in
`worker/mcp_tool_errors.js`. The dispatcher error envelope remains in the MCP
transport, while the error-code authority has a single module-level allowlist
for known domain errors, typed bounded RunPod failures, and the legacy adapter
collapse. Unknown exceptions return only `INTERNAL_ERROR`. All 172 Sites tests
pass; the Worker graph is acyclic across 62 modules. Independent security
review found no actionable issues. Public error strings remain compatible.

**Progress (2026-11-28):** bounded byte collection for external HTTP response
bodies now has one implementation in `worker/http_response_body.js`. GitHub,
Google OAuth/Colab MCP, the source-contract reader, Modal and RunPod clients
retain their own status handling, parsing and public error codes. The shared
reader owns declared/streamed size enforcement, body cancellation and optional
abort handling. The Worker architecture check rejects raw response-stream
readers outside this module. Sites passes 186 tests across 67 acyclic runtime
modules; the exact pushed head and CI are recorded in the progress log.

### A8. Split test fixtures by contract and reuse domain builders

- **Evidence:** Sites `index.test.js` measured 3,444 lines at source candidate
  `615e039`; at head `ae2f1fc` it is 2,435 lines after contract, source,
  authentication, and read-model route tests were extracted. It still combines
  route, capability, provider,
  cancellation, artifact and run-list integration concerns. Gateway
  store/worker tests are also large. The suite has valuable runtime contracts.
- **Work:** partition tests by domain and lifecycle; extract only stable test
  builders. Preserve explicit failure cases and avoid generic fixture engines.
- **Done when:** a contributor can run one domain's tests and understand its
  setup; full CI still covers public schemas, migrations, replay and cleanup.
- **Progress (2026-11-28):** moved the 631-line owner-selected training
  registration integration test out of `index.test.js` into
  `training_registration.integration.test.js`. The test keeps the SQLite/D1
  behavior and assertions; it now owns only the minimal worker environment it
  needs. It is 680 lines at current head. The full suite has grown to 163 tests
  and the Worker graph to 52 modules. Further lifecycle groups and repeated
  fixture shapes still need inventory before introducing shared builders.
- **Progress (2026-11-28):** moved the public anonymous-request challenge and
  OAuth bearer audience/scope HTTP route tests into
  `worker/mcp_request_auth.integration.test.js`. Its local D1 fixture is
  purpose-built for token lookup and empty run listing, so it no longer depends
  on the broad `index.test.js` environment builder. Focused tests pass (2/2),
  the full suite remains 163/163, and `index.test.js` shrank by 48 lines.
- **Progress (2026-11-28):** moved seven owner-scoped run-list and status/result
  HTTP integration cases to `worker/experiment_read_models.integration.test.js`.
  The new file uses a minimal per-case D1 fixture rather than the provider-heavy
  general environment. All seven focused cases and the complete 163-test Sites
  suite pass. `index.test.js` shrank by 201 lines to 2,435 lines; the extracted
  file is 222 lines. Filtering, pagination, provider provenance, terminal
  cleanup state, and cross-owner privacy assertions remain intact.
- **Progress (2026-11-29):** the ChatGPT identity-allowlist denial test now
  lives in `worker/mcp_request_auth.integration.test.js`, beside anonymous,
  OAuth scope/audience, and shared-owner transport cases. It proves rejection
  happens before D1 access. Assertions and request contract are unchanged; the
  general `index.test.js` no longer owns this authentication concern.
- **Progress (2026-11-29):** five Worker integration suites now use the shared
  `test-support/mcp_tools_call.js` helper for the same authenticated JSON-RPC
  `tools/call` envelope. The helper centralizes only request construction;
  each suite retains its own owner identity, tool arguments and assertions.
  It is outside the Worker runtime inventory and does not affect packaging.
- **Progress (2026-11-29):** extracted the embedded SQLite/D1 and authenticated
  MCP setup from the 707-line training registration integration test into
  `test-support/training_registration_fixture.js`. Split the scenario into
  three tests for basic owner-scoped registration, owner-selected GitHub
  source inspection, and MAP plan authorization/budget/cleanup. Every test
  receives a fresh database. The focused file passes 3/3, all 249 Sites tests
  pass, the 86-module Worker graph is acyclic, D1 migration replay/build/artifact
  validation pass, and the fixture stays outside Worker packaging.
- **Progress (2026-11-29):** refreshed `repository-map.md` after A47 so its
  source reference and measured test file sizes match the measured source
  snapshot. The map continues to distinguish source structure from release
  and hosted behavior.
- **Progress (2026-11-29):** the helper now also owns the exact Site-owner
  `tools/call` construction for capabilities, malformed-input and artifact
  integration cases. Six Worker test files share the contract. OAuth bearer
  and protocol-negotiation requests remain locally explicit because their
  transport/authentication contracts differ.
- **Progress (2026-11-29):** `google_colab_operation_store.test.js` no longer
  recreates abbreviated `gateway_delegated_plans` and Colab journal schemas.
  It applies the repository's ordered D1 migrations before inserting its plan,
  so schema constraints and forward changes are part of the test contract. The
  focused tests pass 2/2 and the complete Sites suite passes 253/253; no generic
  SQLite adapter was introduced because adjacent fixtures have different D1
  operations and transaction needs.
- **Progress (2026-11-29):** Colab recovery/cleanup integration cases now also
  use the migrated D1 schema instead of hand-written plan/account tables. The
  lifecycle suite uses `test-support/migrated_sites_database.js`; the focused
  operation-store suite keeps `apply_sites_migrations.js` because its own
  fixture exposes a narrower D1 surface. Focused tests pass 3/3 and the
  complete Sites suite passes 253/253.
- **Progress (2026-11-29):** delegated run-state projection and provider
  adapter store tests also use the same migration-backed SQLite setup. Their
  shortened `gateway_delegated_plans` schemas were removed. Focused read-model
  and adapter-store tests pass 11/11; the full Sites suite remains 253/253.
- **Progress (2026-11-29):** terminal training-state and training-tool tests
  now share `test-support/training_plan_fixture.js` for a migrated
  `training_registrations`/`training_plans` schema, seeded owner plan, and D1
  binding. The two test modules no longer duplicate the terminal-result schema
  or binding adapter. Focused training-state tests pass 7/7; full Sites suite
  passes 253/253.
- **Progress (2026-11-29):** prepared-plan cancellation integration cases now
  use the ordered migration fixture instead of partial handwritten `plans` and
  `runs` tables. Owner cancellation/idempotence and cross-owner denial remain
  covered. Focused cancellation tests pass 7/7 and the full Sites suite passes
  253/253.
- **Progress (2026-11-29):** `test-support/migrated_sites_database.js` now
  owns ordered migration loading and the transactional SQLite D1 test adapter.
  Training-plan and cancellation fixtures share it. Provider-budget reservation
  cases were moved from partial handwritten tables to current migrations,
  exercising production foreign keys and monthly/per-run policy constraints.
  Full Sites tests pass 253/253, migration replay, Worker build, and artifact
  validation pass; the helper remains outside Worker packaging.
- **Progress (2026-11-29):** the training-registration integration fixture now
  uses the complete ordered migration set and shared D1 adapter, removing its
  copied migration list, hand-built provider-budget tables, and duplicate
  adapter. The three registration/source/plan cases pass against current schema
  constraints; the complete Sites suite remains 253/253.
- **Progress (2026-11-29):** Colab operation-store and provider-adapter store
  tests now share the migrated Sites D1 adapter, keeping only their domain
  seeding and assertions local. Five focused tests and the full 253-test Sites
  suite pass; migration replay, build, and artifact validation pass.
- **Progress (2026-11-29):** RunPod lifecycle integration tests now use the
  shared migration-backed D1 adapter. Only their lease-transition fault
  injection remains local. All 13 lifecycle cases and the complete 253-test
  Sites suite pass; migration replay, build, and artifact validation pass.
- **Progress (2026-11-29):** RunPod account-lease tests now use the same
  migrated D1 adapter rather than a duplicated migration loader and binding.
  The three lease tests and all Sites tests pass.
- **Progress (2026-11-29):** Colab lifecycle recovery tests now use the shared
  migration-backed D1 adapter as well. The focused lifecycle case passes; all
  253 Sites tests, D1 forward migration replay, Worker build, artifact
  validation and the 88-module acyclic/reachable architecture check pass.
  Exact-head CI and Project bridge both pass for the source commit. The test
  helper remains outside Worker packaging.
- **Progress (2026-11-29):** GitHub App connection and external MCP OAuth tests
  no longer keep their own selected migration lists or transactional D1
  adapters. The 23 focused OAuth tests and full 253-test Sites suite pass;
  exact-head CI 1174/Project bridge 970 and CI 1175/Project bridge 971 pass.
- **Progress (2026-11-29):** Colab account connection and training submit
  authorization tests now use the same complete migrated DB adapter. Their six
  focused tests and the full Sites suite pass; exact-head CI 1176 and Project
  bridge 972 pass.
- **Progress (2026-11-29):** the Colab hosted-MCP client tests now share that
  D1 fixture, removing the final duplicate one-migration adapter in this
  group. Focused tests pass 5/5; the full Sites suite passes 253/253, migration
  replay, Worker build and artifact validation pass. Exact-head CI 1176 and
  Project bridge 972 pass.
- **Progress (2026-11-29):** migrated the remaining SQLite-backed read-model
  and Worker route tests onto the shared current-schema adapter. All 253 Sites
  tests, migration replay, Worker build, artifact validation, and the 88-module
  reachability/cycle check pass. Source head `c4d534a` passes exact-head CI
  1178 and Project bridge 974.
- **Progress (2026-11-29):** the Worker architecture check now enforces one
  owner for SQLite-backed Sites test databases. No Worker test or other
  test-support module may import `node:sqlite` directly; the current fixture
  remains outside the runtime package. Architecture script tests pass 3/3;
  exact-head CI 1179 and Project bridge 975 pass.

### A9. Consolidate Python/Gateway provider runtime duplication by consumer

- **Evidence:** Kaggle and Hugging Face provider implementation has one
  canonical owner under `sites/gpu-control-sites/modal/provider_runtime/`.
  Five Gateway import paths (`kaggle_backend`, `huggingface_space_backend`,
  `huggingface_artifacts`, `kaggle_bridge`, and `orbitune_workload`) alias those
  exact module objects through `_sites_provider_runtime.py`. Gateway registry,
  worker, inventory code and existing tests still call those import paths;
  Docker images package the shared runtime. Root `src/gpu_control` remains a
  separate reusable control library rather than a second implementation of
  these provider adapters. It has no reverse imports from Gateway or the Sites
  provider runtime; Gateway consumes its capability, selection, pricing, and
  execution contracts.
- **Work:** build an import/call graph. Keep one provider implementation for
  Kaggle/HF semantics; retain only compatibility facades with real callers.
  Retire a facade only alongside its Gateway caller or after those callers use
  the canonical namespace and packaging still excludes unrelated Gateway
  services.
- **Done when:** one implementation owns each provider protocol, with
  intentional compatibility facades only where a real external caller needs
  them.
- **Progress (2026-11-28):** the loader resolves either the repository
  checkout's Sites-owned runtime or the copy packaged in the Gateway image;
  both Gateway Dockerfiles copy that canonical directory. The five Gateway
  facades replace their `sys.modules` entry with the canonical implementation.
  Added an identity contract test for all five paths to the provider-runtime
  CI workflow, and the full workflow test selection passes locally. This
  confirms no second implementation is being maintained; Gateway callers still
  justify the import facades, so removing them now would spread migration work
  or break callers. The service-level Gateway retirement decision remains
  open under A4.

## P3 — standards that prevent regression

### A10. Normalize error, lifecycle and plan schemas across runtimes

- **Work:** define stable versioned schemas for plan, provider observation,
  cleanup, artifacts, capabilities and typed errors. Generate validators/docs
  or run cross-language conformance fixtures; do not hand-duplicate semantic
  rules.
- **Done when:** Worker, adapter and any retained Gateway pass identical
  contract fixtures and fail closed on unknown versions/fields.
- **Progress (2026-11-28):** Python core plan, workload, capability,
  lifecycle, and result fingerprints now delegate canonical JSON bytes and
  SHA-256 formatting to `src/gpu_control/canonical_json.py`. A focused
  architecture test prevents those model modules from reintroducing direct
  `json.dumps`/`hashlib.sha256` implementations. The Worker keeps its own
  runtime-local serializer; matching persisted contracts still need
  cross-runtime fixtures before claiming end-to-end normalization.
  Worker signing/fingerprint test fixtures now import the runtime-owned
  `worker/canonical_json.js`; four local serializer copies were removed. The
  Worker architecture check prevents those fixture-local copies from
  returning. A shared byte-vector corpus now exercises the actual Worker and
  Modal adapter encoders for their signed HTTP request contract; the Modal
  runtime's duplicate canonical encoders were consolidated behind
  `modal/canonical_json.py`. Other persisted cross-runtime contracts still
  require their own conformance fixtures. Completion v2/v3 HMAC payloads now
  use the Python core canonical JSON authority; fixed MAC vectors preserve both
  existing wire contracts, and the source guard covers the signing functions.
  RunPod pricing, occupancy, and reconciliation timestamps now share
  `providers/runpod_time.py`; a package-boundary AST test keeps direct parsing
  and duplicate UTC `Z` formatting in that owner. Provider-specific input
  messages remain at their existing call boundaries. Other provider families
  and cross-runtime lifecycle schemas remain open. Persisted execution,
  lifecycle, result, and provider-capture objects now share `json_object.py`
  for duplicate-key rejection and JSON object decoding; their distinct size
  limits and error classes remain owned by each domain module, with a guard
  against reintroducing direct decoders.

### A11. Inventory and normalize configuration

- **Work:** enumerate env vars by owner, secret/config type, provider, stage,
  default, validation, and current consumers. Centralize parse/validation by
  domain; reject contradictory or orphaned settings. Never print secret values.
- **Done when:** every runtime setting has one owner and test; no undocumented
  magic fallback or stale configuration can advertise an unavailable route.
- **Progress (2026-11-28):** owner-selected runtime image, hourly/staging
  rates, quote expiry, runtime, and cost/monthly ceilings are parsed only by
  `worker/training_runtime_profile.js`. The training plan consumes that
  normalized object, and the architecture check forbids raw reads elsewhere.
  Focused validation covers configured and missing values. MAP-specific
  source, image, quote, runtime, and monthly settings now have the same
  normalization boundary and guard. The MAP admission flag is parsed at that
  boundary but remains a separate live gate from profile validity. RunPod
  relay readiness now delegates to the provider adapter's full URL, HMAC-key,
  and proxy-token validator, so configuration reporting cannot accept relay
  strings that dispatch will reject. Modal provider-health cooldown policy is
  now owned by `provider_health_policy.js`, and its lifecycle test derives the
  elapsed time from that owner. In the Modal adapter, owner-selected
  admission is also parsed through one literal-true configuration function
  shared by capability status and dispatch. MAP's Modal function entrypoint
  and submit backend now share one parser for the pinned source, image, runtime,
  price, and quote-expiry profile. Other provider configuration still needs
  the wider inventory. Modal packaging tests now enforce those two established
  configuration ownership boundaries with an AST check over runtime modules.
  The Worker Modal CPU Admission flag is also interpreted once by
  `modal_cpu_policy.js`; capability, health, and submit paths consume the same
  fail-closed predicate, and the Worker architecture check rejects direct
  reads elsewhere. Google Colab OAuth callback validation and request matching
  now share `google_colab_connection.js`; the architecture check rejects raw
  callback-setting reads in route modules.

### A12. Add architecture checks only after rules have an owner

- **Work:** enforce generated registry freshness, forbidden dependency
  directions, no control imports from workload payloads, migration append-only
  policy, schema parity, and source/deployment status labels in CI.
- **Done when:** checks reject an actual known regression and give a local,
  actionable message; avoid broad lint rules with no established invariant.

**Progress:** `npm test` runs `scripts/check-worker-architecture.mjs`, which
uses the same static Worker import graph as packaging. It checks static in-tree
imports and static re-exports, rejects dynamic imports and entrypoint backedges,
and fails on cycles. Script-level fixtures now guard named/wildcard re-export
edges and reject semicolonless re-export syntax.
The check also enforces that only `runpod_admission.js` reads RunPod's live
completion-transport and admission bindings; a direct read in another Worker
module fails with a local actionable error.
The build copies the modules reachable from `index.js` and fails if a runtime
module is orphaned. This establishes Worker dependency and packaging rules.
Modal runtime packaging tests also build a static import graph across adapter
modules and its packaged provider runtime, reject cycles with a path, and
exercise the cycle failure using a synthetic two-module fixture. Literal
`importlib.import_module` references to in-tree modules are included;
non-literal dynamic imports and the broader legacy Gateway Python service
graph remain outside this check. Cross-runtime schema parity remains open. A D1 migration guard now
compares the branch against its event base and rejects edits, removals, renames,
or insertion before committed history; local regression fixtures cover these
cases and appended migrations. Hosted verification is pending for this change.

**Progress (2026-11-28):** `tests/test_package_boundaries.py` parses the reusable
`src/gpu_control` package and rejects imports from Gateway or the Sites-owned
provider runtime. The root Python suite passes 616 tests and five subtests (one
skipped). The D1 replay test now treats the migration directory as its
authoritative filename inventory and checks only that version prefixes remain
ordered, unique, and gap-free.

**Progress (2026-11-29):** the Python package-boundary suite now asserts that
RunPod evidence timestamp parsing and UTC `Z` formatting have one implementation
in `providers/runpod_time.py`. A regression fails with the offending source
path if a RunPod module reintroduces direct `datetime.fromisoformat` parsing or
UTC formatting.

**Progress (2026-11-29):** execution, lifecycle, result-manifest, and provider
capture decoders now share `gpu_control.json_object`; the AST guard rejects
direct `json.loads` in those four domain modules. Their size limits remain
different because the persisted contracts have different bounded payloads.

**Progress (2026-11-28):** Gateway's legacy Kaggle/Hugging Face deployment
fixture and the Sites registry repeat provider identity, immutable source,
image, resource, and GPU pins. A focused Gateway contract test now checks those
shared facts against the Sites registry. Gateway-specific resource limits,
transport, cleanup, and cost policy remain independently owned because their
meanings and lifecycle differ; the two JSON files are not interchangeable
runtime registries. Retiring or generating the legacy deployment contract is
still gated by A4 and the external-operator decision.

**Progress (2026-11-28):** the legacy Gateway worker image no longer copies a
second Kaggle/ZeroGPU payload tree. The adapter's `provider_runtime` directory
is the actual source consumed by its staging code; Gateway's duplicate payloads
were only read by a stale source test. Tests now inspect the canonical payload,
and Gateway CI runs those payload contracts plus its previously uninvoked
systemd-template tests and syntax verifier. CPU smoke and tiny-LM assets remain
separate because they have independent consumers.

**Progress (2026-11-28):** `validate-artifact.mjs` no longer maintains a
hand-written list of historical migration filenames and SQL fragments. It
verifies that every source migration is copied byte-for-byte into the built
artifact. Schema behavior belongs to the SQLite migration replay tests, which
exercise persisted rows, constraints, provider budget transitions, and
forward compatibility. The complete source history remains protected by the
append-only CI guard above.
The validator also compares the packaged hosting manifest byte-for-byte with
`.openai/hosting.json`, leaving project ID and binding names with one owner.

## Decision queue

1. Can the legacy Gateway package and Compose/systemd deployment contract be
   retired without breaking an external operator? Repository CI and current
   Sites flow do not use that service, but external consumers are not observable
   from this checkout.
2. Is Colab integrated through the shared Sites lifecycle, and what Google
   session/quota/cancel mechanism is acceptable?
3. What strict execution profile, cancellation guarantee and cost evidence are
   required before RunPod can execute arbitrary owner-selected repository
   code? The implemented owner-selected route currently covers Modal; fixed
   Kaggle/HF/RunPod workloads do not imply this capability.

**Resolved:** Modal CPU, fixed GPU, and training reservations share the Sites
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


**Progress (2026-11-28):** read-only provider/workload capability projection
now lives in `worker/provider_capabilities.js`; fixed Modal CPU resource and
cost policy lives in `worker/modal_cpu_policy.js`. The Worker entrypoint now
composes the capability query instead of owning its provider matrix and
owner-training readiness logic. This preserves the current behavior and does
not enable GPU admission or add a provider. The composition root remains large;
next A7 work should extract coherent domain operations with explicit ports,
while the end-to-end external-GPU acceptance and provider security gates stay
separate completion requirements.


**Progress (2026-11-28):** D1/R2 result artifact persistence, cancellation-race cleanup, owner-bound lookup, metadata/checksum verification, and bounded base64 chunk reads now live in `worker/run_artifacts.js`. The entrypoint delegates both Modal result finalization and `experiment_artifact`; a static architecture check keeps direct R2 get/put/delete calls inside this module. Existing artifact identifiers remain readable for stored runs. Focused module tests cover writes, cancellation cleanup, integrity, chunking, and size bounds. `index.js` is now 2,119 lines; the import graph is acyclic across 35 Worker runtime modules.

**Progress (2026-11-28):** fixed registered-workload ID validation and translation to immutable provider plan defaults now live in `worker/registered_prepare.js`. It owns the optional Kaggle-to-ZeroGPU artifact-reference resolution and uses the workload registry as the source for CPU/Kaggle/RunPod/Modal defaults. Existing `experiment_prepare` input and result contracts are unchanged. The entrypoint fell from 2,119 to 2,022 lines from parent `6cc311a`; direct module tests cover fixed defaults and fail-closed unknown IDs.


**Progress (2026-11-28):** owner-authorized Modal health checking now has one
authority in `worker/provider_health_diagnostic.js`. Both `experiment_provider_health`
and `experiment_submit` use the same workspace rate limit, plan one-use gate,
provider probe and persisted readiness result; submit can reuse a successful
plan health check. The existing submit contract is adapted at the caller so its
error codes remain compatible. `worker/index.js` fell from 2,022 to 1,875
lines from parent `30c77fc`; the 37-module graph remains acyclic.


**Progress (2026-11-28):** bounded Modal CPU plan validation, fingerprinting,
owner/idempotency persistence and response projection now live in
`worker/prepare_modal_cpu_plan.js`. The 10-minute single-use human
authorization lifetime has one authority in `worker/human_authorization_policy.js`
shared with the confirmation routes. Provider routing stays in the Worker
dispatcher; CPU plan creation is now its own domain operation. `index.js` fell
from 1,875 to 1,854 lines from parent `36935b3`.


**Progress (2026-11-28):** all Worker production SHA-256 digest generation now
uses `worker/sha256.js`, which defines the text-or-byte input contract and
canonical lowercase hex encoding. PKCE callers use the same byte digest before
base64url encoding. Removed parallel implementations from the entrypoint,
OAuth, provider, artifact and training modules. Known-vector tests cover text,
bytes, the empty digest and invalid input. The worker graph is acyclic across
40 runtime modules; `index.js` is 1,850 lines.

**Progress (2026-11-28):** `worker/experiment_list.js` now owns the shared
read model that merges owner-scoped local and delegated-provider runs, projects
their lifecycle/cleanup evidence, and applies filters and cursors. The MCP
contract and persisted state are unchanged; this reduces dispatch composition
without creating a second provider lifecycle. All 148 Worker tests pass and
the Worker import graph remains acyclic across 41 runtime modules.

**Progress (2026-11-28):** `worker/experiment_status.js` now owns local
owner-scoped run status/result reads, bounded output projection, and provider
sync callbacks for the common Sites ledger. Delegated plans retain their
existing adapter lifecycle and take precedence before this local path. The
Worker dispatcher shrank from 1,752 to 1,707 lines; all 148 Worker tests and
the 42-module acyclic import-graph check pass.

**Progress (2026-11-28):** execution-origin classification now has one
authority in `worker/execution_origin.js`, shared by the run-list and
status/result read models. It accepts only a run-bound cleanup receipt for the
retired local Runner classification. All 148 Worker tests pass and packaging
includes the 43-module acyclic Worker graph.

**Progress (2026-11-28):** `worker/provider_adapter_run_store.js` now owns
owner-scoped delegated-plan lookup, bounded adapter-state persistence and
redaction of private provider handles from MCP responses. Provider submission
policy remains in the orchestrator. Focused storage tests and the complete 151
Worker tests pass; the 44-module import graph is acyclic.

**Progress (2026-11-28):** `worker/local_run_cancellation.js` now owns local
queued/running cancellation transitions and dispatches RunPod cancellation
through its lifecycle adapter. Delegated cancellation remains adapter-owned;
Modal CPU cancellation remains a persisted cooperative request. The shared
151-test suite passes with an acyclic 45-module graph.

**Progress (2026-11-28):** `worker/run_reconciliation.js` now owns recovery
selection and result aggregation for existing delegated and RunPod runs. It
invokes existing lifecycle adapters and never submits new work. The complete
151-test suite, D1 migration check, Worker build and artifact verification
pass; the import graph is acyclic across 46 runtime modules.

**Progress (2026-11-28):** the owner-bound Modal CPU submit workflow now lives
in `worker/modal_cpu_submission.js`. It centralizes exact plan and single-use
authorization matching, health gating, budget reservation, idempotent run
creation and lost-submit recovery behind explicit provider/helper ports. All
151 Worker tests pass; the 47-module graph is acyclic and the packaged artifact
validates.

**Progress (2026-11-28):** Modal CPU status/submit/cancel synchronization,
bounded missing-Sandbox recovery, result verification and artifact finalization
now live in `worker/modal_cpu_lifecycle.js`. The dispatcher composes lifecycle
operations through narrow imports, and provider result trust rules stay with
their provider. All 151 Worker tests, D1 migration checks, build and artifact
validation pass; the 48-module graph remains acyclic. Exact-head CI is pending.

**Progress (2026-11-28):** adapter-backed prepare, authorization, provider
budget/lease claims, submit recovery and existing-run lifecycle routing now live
in `worker/delegated_experiment_lifecycle.js`. The dispatcher supplies the
short-lived Modal account evidence and secure random source, and chooses the
native or delegated lifecycle. This keeps the shared D1 run and authorization
contracts intact for all compatible MCP clients. All 151 Worker tests pass;
the 49-module graph is acyclic; D1 migration, build and artifact validation
pass. Independent Security Review found no actionable findings.


**Progress (2026-11-28):** provider-specific D1 reservation checks now share
the authoritative `worker/provider_budget_policy.js` module with budget
projection and shared Modal reservation construction. Added SQLite-backed
checks for RunPod per-run ceilings, exact retry binding and fail-closed unknown
providers. All 152 Worker tests, migration checks, build and artifact
validation pass; the graph remains acyclic across 49 modules.

**Progress (2026-11-28):** `worker/mcp_request_auth.js` now owns ChatGPT Sites
identity-header interpretation, allowlist resolution, OAuth principal
verification and bearer challenge construction. A static architecture guard
restricts those identity sources to the dedicated request-auth boundary. All
156 Worker tests, migration checks, build and artifact validation pass; the
acyclic Worker graph contains 50 runtime modules. Independent Security Review
found no actionable findings.

**Progress (2026-11-28):** moved public MCP schema/description assertions to
`worker/mcp_tool_contract.test.js`, GitHub source pinning cases to
`worker/training_source.test.js`. `worker/index.test.js` shrank from 3,445 to
3,326 lines at that checkpoint without dropping coverage. At head `ae2f1fc`,
it is 2,435 lines; all 163 Worker tests pass locally and the graph is acyclic
across 52 runtime modules. The 7-test read-model and 2-test request-auth route
slices pass on their own.

**Progress (2026-11-28):** the shared `MAP_TRAINING_CONTROL_PLANE_SHA`
authorization identity now has one Worker binding reader in
`worker/training_security_configuration.js`; capabilities, plan submission,
and Site confirmation routes use that boundary. A static architecture check
prevents direct reads elsewhere. All 163 Worker tests, migration checks,
build, and artifact validation pass; the 52-module graph is acyclic.
