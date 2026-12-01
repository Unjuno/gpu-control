# Project status

## Current source and release status — 2026-12-01

### Colab retirement and owner-training lifecycle candidate — 2026-12-01

- **Candidate branch:** [Draft PR #81](https://github.com/Unjuno/gpu-control/pull/81),
  `codex/colab-retirement-four-provider`; latest product-code revision is
  `885eeac94fa483a755607de7bc8e1445c2a12a14` (A310 Modal resource binding guard; A309 Modal Provider Adapter resource identity; A308 Modal resource ownership guard; A307 custom GitHub MCP routing;
  A306 included-quota provider ceilings; A305 paid
  provider budget ceilings
  in the catalog; A303 RunPod endpoint catalog ownership; A302 cross-runtime
  MAP identity; A301 MAP corpus volume ownership; A300 removal of an unused
  mixed Gateway env template; A299 Worker graph
  refresh; A298 publish terminal ZeroGPU results first observed during status polling; A297 ZeroGPU completion fixture and exact-head CI repair; A293 preserve typed ZeroGPU state error in submit journal; A292 preserve uncertain ZeroGPU receipt state; A291 owner-training cancellation eligibility; A290 owner-training reconciliation order; A289 owner-training budget readiness; A288 legacy training-state reconciliation; A287 public terminal-state authority; A286 canonical provider terminal policy; A285 R2 artifact-read gating; A284 local result/artifact
  readiness; A3 adapter error-boundary
  classification; A282 retired-result terminal-state gate; A281 terminal-cleanup result/artifact gate; A280 Colab history
  artifact boundary; A279 cleanup-evidence
  monotonicity; A278 shared lifecycle state contract; A277 monotonic delegated
  provider observations; A276 definite Modal rejection reservation release;
  A275 ZeroGPU cancellation metadata; A274 adapter error distinction; A273
  owner-training status and result-safety fix). It is
  stacked on PR #72's exact open head
  `eac60eaa6bfbf0088a5a9392ece840a17afa8810` through
  base branch `codex/training-cleanup-reconcile`. Neither PR is merged or
  deployed. PR #72 targets `codex/gpu-control-refactor-stack-07`. The A305
  product-code commit is the branch head at this status refresh; a later
  documentation-only status commit may advance the PR ref without changing
  this product-code revision.
- **A292 ZeroGPU uncertainty:** the Space now reports a missing in-memory run
  receipt as unknown rather than failed. The Modal adapter exposes the bounded
  `PROVIDER_STATE_UNAVAILABLE` error without persisting a terminal state or
  retrying submission. ZeroGPU cancellation is explicitly unsupported; neither
  the adapter nor the Space fabricates cancellation. Provider-runtime tests,
  the Sites suite (292/292), Python suite (738 passed, 1 skipped, 5 subtests),
  Worker build, artifact and migration checks pass.
  Deployment requires updating the allowlisted private Space and recording its
  new immutable revision and contract digest first; do not deploy the adapter
  alone.
  All nine exact-head CI checks pass on A292 commit
  `24c2c1dff31b4627e8af3b59115b74f7d18f550e` (Actions runs `46600044047`,
  `46600044078`, `46600044096`). A293 focused submit-journal and adapter
  classification tests pass (41/41); all nine exact-head CI checks pass on
  `80005303af9d24f10ed652d3fe3bb8d070aa6e91` (Actions runs `46600977443`,
  `46600977456`, `46600977661`).
- **A294 recovery guidance:** the MCP `experiment_status` description now tells
  agents to retain the exact run, retry status or reconcile, and never submit a
  replacement after `PROVIDER_STATE_UNAVAILABLE`. The focused tool-contract
  suite passes (6/6). All nine PR checks also passed on the docs-only descendant
  `1bb0ce09895c686da6c17489bd738338b202859f` (Actions runs `46602937004`,
  `46602936965`, `46602936980`). No provider operation or deployment occurred.
- **A296 ZeroGPU completion durability:** completion receipts are written once
  to the existing `gateway_delegated_plans` D1 row using a bounded run-bound
  capability; the trusted Modal adapter sends the receipt after the Space call
  returns, and the existing Python adapter remains the result normalizer.
  Independent review found and verified fixes for redirect forwarding and
  invalid-token D1 read amplification. The 2026-12-01 exact-head runs for
  `02c74ddad76cfe79bf99afc4c38ce746913df31e` all succeeded: CI
  `46610543892`, provider/Gateway contracts `46610544052`, and Project
  bridge `46610543914`. A backend test fixture was updated after its first
  exact-head run exposed a missing completion capability. The local full Modal
  suite remains unavailable because the environment lacks `modal`; focused
  Modal/ZeroGPU tests passed 33/33. Source only: D1 migration is unapplied and
  neither the private Space nor Sites adapter has been deployed. A crash before
  callback persistence still leaves the run unresolved.
- **A298 ZeroGPU status-poll recovery:** normal status/result calls now pass the
  existing run-bound capability through the authenticated adapter while no
  durable receipt exists. A terminal result first observed by a fresh `/status`
  poll is posted through the same callback, covering loss of the adapter's
  response before the Space restarts. Sites 296/296 and focused adapter/backend
  tests pass locally; independent read-only security review found no issues.
  Exact-head CI passes on `c9170fd9e22107792900a93468a8d5dc7bcedf60` (CI
  `46612785910`, provider/Gateway contracts `46612785909`, Project bridge
  `46612785943`). This remains source-only and does not recover a result lost
  before any adapter poll observes it.
- **A299–A312 architecture/configuration batches:** A299 refreshes the Worker
  graph (102 runtime modules, 372 static edges after subsequent batches); A300
  removes an unconsumed mixed Gateway environment template; A302 defines MAP
  Modal/Worker resource identities in one generated contract; A303 moves the
  fixed RunPod endpoint into the generated provider catalog, removes the
  duplicate Sites environment setting, and checks the catalog against
  repository-state approval records. A305 makes paid Sites monthly/per-run
  budget ceilings catalog-owned, validates runtime D1 policy against them,
  derives owner-training bounds and MCP cost descriptions, and guards the
  applied migration values without rewriting migration history. A306 adds
  zero monthly/per-run monetary ceilings for Kaggle and Hugging Face ZeroGPU
  to the same catalog and validates the existing D1 policy rows against them;
  this does not represent or change live provider quota. Sites tests pass
  (13 script, 297 Worker), D1 forward migration and build pass. Exact-head
  Actions for A306 `94d7a0a8ea36971b427318478455df5a0e84f6e4` succeeded:
  CI `46624750357`, provider/Gateway contracts `46624750233`, and Project
  bridge `46624750241`. No provider account state was accessed.
- **A307 MCP routing guidance:** `experiment_prepare` now says it covers fixed
  registered workloads and directs an owner-selected GitHub model to
  `training_register` → `training_prepare`, keeping the registration ID
  internal. The tool-contract test, full Sites suite (13 script, 297 Worker),
  D1 forward migration, build, and exact-head Actions passed. Source-only
  guidance change; the live ChatGPT client catalog remains pre-PR.
- **A308 Modal resource ownership:** the configuration inventory now names the
  source owners for the Sites, Provider Adapter, MAP, and isolated GPU canary
  Apps/resources. An AST regression constrains Modal App, persistent Volume,
  Dict, and Secret declaration sites while distinguishing runtime lookups.
  Focused Modal ownership tests pass (4), as does the CI-selected adapter/MAP
  test set (75). CI, provider/Gateway contracts, and Project bridge all pass on
  exact head `43b68d06319407b312c6b6db023517198cddbdad` (Actions
  `46627512655`, `46627512990`, `46627512640`). This source inventory does not
  establish hosted resource or Secret state.
- **A309 Modal resource identity:** `modal_resource_identity.py` now owns the
  owner-training resource ID, derived App name, and Provider Adapter Volume,
  Dict, and Secret names. A regression prevents duplicate literals across
  Modal runtime modules. The full Modal suite passes (205), and Python
  compileall passes. Exact-head Actions on
  `6f61601b3058c850cd51a9e4adc5ddc4455fef2b` all pass: CI `46629025461`,
  provider/Gateway contracts `46629025408`, and Project bridge `46629025443`.
  Existing resource names and hosted Modal state were not changed or inspected.
- **A310 Modal resource binding guard:** the AST contract now checks that each
  Provider Adapter App, Volume, Dict, and Secret declaration uses its assigned
  canonical identity. The full Modal suite passes (206), as do exact-head
  Actions on `885eeac94fa483a755607de7bc8e1445c2a12a14`: CI `46629915427`,
  provider/Gateway contracts `46629915521`, and Project bridge `46629915496`.
  Hosted Modal state remains uninspected.
- **A311 architecture inventory alignment:** updated the deployment resource
  table and backlog summaries to reflect the current Provider Adapter identity
  module and generated MAP identity contract. Historical ADRs remain unchanged.
  Exact-head Actions pass on `98d02fc97f7b8769bc4d41b5e09833768bce51e5`: CI
  `46630747257`, provider/Gateway contracts `46630747614`, and Project bridge
  `46630747158`.
- **A312 Modal configuration handoff guard:** only five named domain readers
  may receive the full process environment from the adapter composition module;
  the AST check tracks common `os.environ` aliases. The full Modal suite passes
  (208) and compileall passes. Exact-head Actions pass on
  `51712bb4b67acb004422170c528c1b5674e3f1df`: CI `46632071645`, provider/Gateway
  contracts `46632072146`, and Project bridge `46632071432`. This does not
  finish A11's deployment/CI variable inventory.
- **A313 GitHub Actions environment inventory:** exact workflow/job/service/step
  environment scopes are now source-tested, including GitHub token consumers,
  MAP image publication, the credential-free Project execution job, and local
  test fixtures. Focused workflow-security tests pass (10). This source check
  does not establish hosted GitHub policy or runtime token grants. See ADR
  0177. Other deployment-resource and hosted-state inventory remains open.
- **A314 RunPod workflow credential scope:** both canary checkouts now disable
  credential persistence, so the later build steps cannot inherit the GitHub
  checkout token through local Git configuration. A regression test covers both
  PR-build and manual-publish jobs. No image publication or hosted permission
  change occurred. See ADR 0178.
- **A316 ChatGPT Sites manifest contract:** artifact validation now checks the
  exact `.openai/hosting.json` schema, Sites project identifier, canonical D1
  and R2 aliases, and MCP capability, in addition to byte-for-byte packaging.
  Local Site build and artifact validation pass. Hosted D1/R2 resource IDs and
  environment revisions remain unverified. See ADR 0179.
- **A317 Modal Secret attachment guard:** the Modal AST contract now enumerates
  every non-test function Secret attachment and permits only the two expected
  Provider Adapter functions to receive the provider and adapter-auth Secrets.
  Focused ownership tests pass. Hosted attachments and Secret values remain
  uninspected. See ADR 0180.
- **GitHub repository policy refresh (read-only, 2026-12-01):** Actions are
  enabled; allowed actions are `all`; repository-enforced SHA pinning is off;
  default workflow-token permissions are read-only and the token cannot approve
  pull requests. The `main` classic protection rule is strict, enforced for
  admins, requires one approval after the latest push and the six current CI
  checks, requires conversation resolution and linear history, and prohibits
  force-push/deletion. Source workflows independently pin external Actions and
  constrain token scopes. These settings were read, not changed. PR #81 remains
  Draft and cannot be merged under this rule without its required review.
- **Security review:** the scoped independent review covered the A296 receipt
  callback and its redirect/replay boundaries; both findings were fixed and
  follow-up found no additional issues. A separate broad Codex Security diff
  scan was attempted for the PR stack but did not start because its worker
  rejected the worktree context; it produced no broad-stack scan report.
- **Live ChatGPT MCP refresh (2026-12-01, read-only):** the connected tool
  catalog still exposes Colab connection/capability tools and accepts
  `google_colab` in provider/prepare schemas. Live capabilities report Colab
  disabled (`GOOGLE_COLAB_OAUTH_NOT_CONFIGURED`) and show only the five
  registered non-Colab workloads; Modal CPU, Kaggle, Hugging Face ZeroGPU, and
  RunPod are enabled, while Modal GPU is blocked by
  `MODAL_GPU_WORKLOAD_ADMISSION_DISABLED`. This is the deployed pre-PR
  contract; PR #81 has not been deployed. `experiment_list(limit=50)` returned
  50 owned records; the ten newest shown were cancelled with cleanup confirmed.
  No run status/result/artifact, provider health, or execution was requested.
  The capabilities call may incur a separate Modal control-function charge;
  actual charges were not inspected.
  See [ADR 0163](architecture/decisions/0163-preserve-uncertain-zerogpu-receipts.md).
- **A284 output-readiness follow-up:** source `bff48d042eee6bdbdb3851d08bf8286c74b8388e`,
  PR docs head `5c1c5a1a` passed all nine exact-head CI checks (Actions runs
  `46588569021`, `46588568885`, `46588568865`). Local Sites tests pass 288/288,
  Modal adapter tests 26/26, Worker graph is acyclic with 100 reachable
  modules, build and D1 forward-migration validation pass. Independent
  follow-up review found no further issue after the lifecycle contract was made
  exhaustive. The change only gates result visibility; it performs no provider
  calls and changes no provider state. The PR remains Draft, unmerged and
  undeployed.
- **A287 lifecycle classification:** `939f90ce` introduces a generated
  public-run terminal/nonterminal partition that remains distinct from provider
  terminal observations (`expired` remains control-plane-owned). Worker and
  Modal bindings are generated from the same contract. Independent source
  review found no issue; all nine exact-head CI checks passed on this commit.
- **A288 legacy training reconciliation:** `bede7a82` fixes old rows whose
  terminal `provider_result_json` lacked `provider_observation_json` and the
  independent cleanup marker. The common projection now reports
  `cleanup_pending` and preserves execution state for list/status, while
  withholding outputs. A provider payload's own `cleanup=confirmed` claim is
  shown as `unknown` without the database marker. Full Sites suite 290/290,
  training lifecycle tests 14/14, Modal adapter 26/26, Worker graph acyclic
  with 100 modules, build, artifact validation, and D1 migration checks pass.
  Independent review found and verified a fix for the cleanup-claim edge case.
  All nine exact-head CI checks passed on A288 code commit `bede7a82` (Actions
  runs `46593442274`, `46593442314`, `46593442344`). No provider run or
  production data was changed.
- **A289 owner-training readiness:** `953d5c5e` derives the lane's budget
  readiness from the validated Modal assessment, rather than only the shared
  policy envelope. A malformed or incomplete Modal budget row can no longer be
  reported as ready for owner-selected training. Focused capability tests pass
  6/6; full Sites suite 291/291, training lifecycle tests 14/14, Modal adapter
  suite 26/26, Worker graph acyclic with 100 modules, build, artifact
  validation, and D1 migration checks pass. Independent review found no issue.
  All nine exact-head CI checks passed (Actions runs `46594807667`,
  `46594807704`, `46594807697`). No account or provider setting was changed.
- **A290 reconciliation ordering:** `1f9f096f` removes the status-race rank map
  from `training_tools.js` and gives comparable local lifecycle progress one
  generated contract shared by Worker and Modal. Terminal states tie at the
  final rank; `uncertain` remains unordered. Full Sites suite passes 291/291;
  Python suite passes 736 tests with 1 skipped and 5 subtests; Modal runtime
  passes 17/17 and the full Modal adapter suite passes. Build, artifact
  validation, D1 forward-migration checks, and `git diff --check` pass. All
  nine exact-head CI checks passed on `1f9f096fd900e255a0f6acbe9d50918baff8db67`
  (Actions runs `46595921944`, `46595922031`, `46595921909`). No provider or
  account state was changed. PR remains Draft and undeployed.
- **A291 cancellation eligibility:** `8e68041f` centralizes owner-training
  cancellable states in the generated lifecycle contract. `staging` and
  `running` allow status plus cancel; `cancel_requested` continues status
  polling but no longer offers a duplicate cancel. Full Sites suite passes
  292/292; Python suite passes 736 tests, 1 skipped and 5 subtests; Modal
  adapter suite passes 193/193. Build, artifact validation, D1 migration and
  generated-contract checks pass. All nine exact-head CI checks passed on
  `8e68041fe61282c7ed91accb19340f412f51358e` (Actions runs `46597548845`,
  `46597548795`, `46597548836`). No provider, account, budget, secret,
  migration, or deployment changed.
- **A285 artifact-read follow-up:** source commit `ecc4b8ef` shares the same
  terminal-success-and-cleanup predicate with direct R2 chunk reads. Focused
  artifact tests pass 7/7 and the full Sites suite passes 289/289; build,
  generated contract/artifact checks, D1 forward-migration validation, Modal
  adapter tests, and `git diff --check` pass. All nine exact-head CI checks pass
  at `ecc4b8ef9a1dad7360cf52377e8597eb44d95dcb` (Actions runs
  `46589029882`, `46589029867`, `46589029859`). Independent source review found
  no issue. No R2 object is returned while cleanup is pending. No provider,
  artifact storage, credentials, budgets, or deployment were changed.
- **A286 lifecycle-contract follow-up:** source `921d89a19c6d7b01b31a35c1001a84f736327d9a`
  routes provider terminal-and-confirmed-cleanup decisions through one
  generated lifecycle policy. Runtime paths and SQL lease/reconcile filters no
  longer duplicate the terminal triplet. Full Sites suite passes 289/289,
  guard permutations and SQL binding tests pass, build and D1 migration checks
  pass, and independent review found no issue. All nine exact-head CI checks
  pass on `921d89a19c6d7b01b31a35c1001a84f736327d9a` (Actions runs
  `46590559527`, `46590559495`, `46590559570`). No provider, account, or live
  run was contacted.
- **Live Colab state (read-only refresh 2026-12-01 04:53 UTC):** the connected
  ChatGPT GPU Control tool registry still exposes four Colab connection and
  capability tools. Its capability, prepare, reconcile and list contracts
  still mention or accept `google_colab`. The live capability response reports
  Colab disabled and unconfigured, but this does not remove the stale tools
  from the ChatGPT client. Google OAuth is not configured, so Google account
  sessions and provider runtimes remain **UNKNOWN**. No credentials or
  external resources were revoked or deleted.
- **Current Codex plugin tool catalog (read-only schema inspection, 2026-12-01):**
  the available GPU Control tool descriptions still include Colab connection
  and capability tools, `google_colab` prepare/list inputs, and Colab-specific
  submit/reconcile instructions. This is direct evidence that the client tool
  catalog has not adopted the source candidate; it is not a fresh provider
  readiness check. No Colab OAuth, runtime, or provider API was accessed.
- **Current capability response (read-only, 2026-12-01 06:54 UTC):** the
  connected MCP reported Modal CPU enabled, Modal GPU disabled by
  `MODAL_GPU_WORKLOAD_ADMISSION_DISABLED`, and Kaggle, Hugging Face ZeroGPU,
  and RunPod enabled. Colab was disabled and unconfigured. Owner-selected
  training was blocked by `GITHUB_APP_NOT_CONFIGURED`; its GitHub connection
  and runtime profile were not configured. The same response reported global
  Modal budget readiness while an unavailable owner-training Modal assessment
  appeared alongside a `true` lane-readiness flag; A289 corrects that source
  projection. The call may incur a separate Modal control-function charge; the
  actual charge was not inspected. It did not call provider health or start an
  experiment.
- **Current run-list response (read-only, 2026-12-01 06:54 UTC):** 50 records
  were returned and more records are available. The most recent record was a
  cancelled Hugging Face ZeroGPU run with `cleanup_state=confirmed`; no status,
  result, artifact, or provider resource was queried. The list reports the
  provider adapter configured. No run was created or changed.
- **Live training state (read-only refresh 2026-12-01 04:53 UTC):**
  `training_list` returned four owner-selected MAP-44M dispatch records, all
  still persisted as `dispatching` with cleanup `unknown`. The list is saved
  control-plane state, not fresh provider evidence. No `training_status` call
  was made because it can delegate provider reconciliation; no run was
  restarted, cancelled, or otherwise modified. The actual provider terminal
  states and resource cleanup remain **UNKNOWN**.
- **Previous live capability consistency (read-only refresh 2026-12-01 04:53 UTC;
  superseded by the 06:54 read below):**
  Modal CPU, Kaggle, Hugging Face and RunPod are reported enabled; Modal GPU is
  disabled with `MODAL_GPU_WORKLOAD_ADMISSION_DISABLED`. The Modal budget
  projection is `$30.00` monthly / `$1.00` per run, while the owner-selected
  training subsection reports `provider_budget_policy_ready=true` and
  `budget_policy.state=unavailable` in the same response. GitHub App access and
  the owner training runtime profile are not configured, so owner-selected
  preparation is blocked. Free-provider quota remaining was not reported.
  The capability tool may call the Modal adapter control function; its
  description warns that a separate charge may apply, and the actual charge
  was not inspected. No health probe or experiment was run.
- **Previous experiment-list snapshot (read-only refresh 2026-12-01 04:53 UTC;
  superseded by the 06:54 read below):** the
  first 50 records were returned and another page is available. This call
  showed historical run rows only; no status, result, artifact, provider
  resource, or cleanup receipt was queried.
- **Candidate changes:** new Colab prepare/submit/capability/reconcile and
  OAuth routes are removed from the active product path. Stale Colab calls
  return `PROVIDER_RETIRED`; historical run and R2 artifact reads remain
  owner-scoped. Existing Colab migrations and history are preserved. The
  active catalog contains Modal, Kaggle, Hugging Face, and RunPod only.
- **A284 result boundary:** `experiment_status` and `experiment_list` share one
  readiness policy. An active provider state cannot expose stored output even
  if cleanup is marked confirmed; successful results and artifact metadata
  require provider success plus confirmed cleanup. Terminal failure diagnostics
  remain available without exposing artifacts.
- **Result/cleanup consistency:** the source candidate withholds active
  provider payloads, local and delegated results, list availability, and
  current or historical artifact reads until the same run is terminal and
  cleanup is confirmed. Historical Colab results additionally require a
  persisted terminal provider state even when a saved nested payload exists.
  Cleanup-pending states remain pollable on the same run. ADRs 0150 and 0151
  record these boundaries; no existing run or artifact was modified.
- Direct local artifact reads also require successful execution and confirmed
  cleanup before R2 access; the path preserves owner binding and full SHA-256
  verification. Pending cleanup blocks retrieval before object reads.
- **Training-state projection follow-up:** the current source candidate now
  derives provider state and cleanup state for `training_status` and
  `training_list` through the same pure projection. A local regression test
  compares dispatching, running, cleanup-pending, and cleanup-confirmed states.
  This source change does not resolve or recheck the production discrepancy;
  deployed state remains as last observed above until a later release and
  owner-scoped live read.
- **A282 validation snapshot:** at source head `5afd7f88248d566ec082521fefc6232a0eb4f055`,
  all 285 Sites tests pass, including the A282 running-state regression;
  Worker architecture/generation guards, build, D1 forward-migration checks,
  and `git diff --check` pass. All nine exact-head CI jobs also pass at this
  revision (Actions runs `46580622081`, `46580622035`, `46580622303`). All
  nine exact-head CI jobs passed on previous A281 source head
  `a72ca302bc19c99cb6eb44c5fd3d63b9c1d9feaa` (Actions runs `46577771977`,
  `46577771956`, `46577771873`). The previous candidate
  `8d6cccd161267859c0b66f98e44c9cfbbdb50602` removes the unreferenced Colab
  artifact writer, renames the legacy reader to
  `readVerifiedColabHistoryArtifactChunk`, and tests rejection of active
  artifact keys before R2 access. Its focused artifact tests pass 7/7 and the
  full Sites suite passes 281/281. All nine exact-head checks pass on
  documentation descendant `203db66bd89d1348f59b6adec50c4311b69873ca`, which
  contains this product-code candidate (Actions runs `46575426558`,
  `46575426572`, `46575426622`). The Worker graph is acyclic and reachable at
  98 modules / 345 edges; build copies all
  98 modules; provider-plan and artifact validation, D1 forward-migration
  checks, and `git diff --check` pass. A277 uses an owner-bound bounded D1
  compare-and-set loop so stale delegated-provider responses cannot regress
  terminal state, cleanup evidence, or persisted results; exact deployed
  projections are returned, and repeated contention fails closed. A276
  atomically releases only the exact unused reservation on a definite
  pre-allocation rejection, preserving reservations when dispatch is uncertain.
  A278 generates provider and owner-training state/cleanup ordering from the
  same canonical contract for Worker and Modal; distinct lifecycle semantics
  remain separate. A279 preserves current cleanup evidence when later provider
  responses are weaker or conflict at equal rank, even if execution state
  advances; it also validates the training-cleanup subset in the contract
  generator. These are offline source checks, not live route acceptance.
  A273 also prevents stale owner-training
  polls from regressing state, hides provider payload until cleanup is durably
  confirmed, and returns the latest D1 projection after a concurrent write.
  A274 maps malformed/mismatched/oversized adapter responses to
  `PROVIDER_ADAPTER_RESPONSE_INVALID`, separately from adapter unavailability,
  authentication failure, and timeout. This does not reveal the cause of
  historical production delegation failures.
  A275 aligns the HF Space's advertised cancel-plus-status lifecycle with its
  revision-pinned adapter endpoints; Kaggle remains explicitly status-only.
  The Codex Security diff-scan launcher rejected the exact range with
  `Review changes requires a non-bare Git worktree with a resolvable HEAD`.
  The independent Codex Security diff scan could not start for this revision,
  so no completed independent report covers it. A managed Standard scan is
  active on an unversioned snapshot of earlier candidate HEAD
  `305b1620060d68d244d989e82c9d3ace8c7fd2db`, but it is broader than the PR diff
  and has not produced a completed report. Daybreak access is not granted, so
  protected scan output may not be displayable. No
  provider execution, secret change, D1 migration application, deploy, or
  production configuration change was performed.
- **Latest code validation:** revision `0329b8e94722532ae04f143e471ae907faff5e80`
  scopes invalid-signature, malformed-envelope, and replay responses to signed
  request verification; authenticated provider exceptions are classified as
  provider operation or artifact retrieval failures. The focused adapter core,
  packaging, and authentication suites pass (55 tests); MCP error mapping tests
  pass (3); generated error bindings are current. All nine exact-head CI jobs
  pass (Actions runs `46584148905`, `46584148931`, and `46584148993`). This is
  source-only; no provider call or deployment occurred.
- **Previous code-head verification:** code commit
  `8868a961b7106e4e7c793c1340da0bba799019a4` passes all nine exact-head
  checks: Python 3.11/3.12/3.13, Sites Worker and D1, Trusted reference
  container, Gateway, Gateway API, Gateway PostgreSQL, and Project bridge
  (Actions runs `46547276936`, `46547277061`, `46547277164`). The full Sites
  suite passes (264), the Worker graph is acyclic across 97 runtime modules,
  and generated registry/provider contracts and `git diff --check` pass.
- **Previous verified PR revision:** A243 removes the four unused Colab MCP schemas,
  descriptions, and annotation entries. A259 removes retired Colab OAuth and
  admission settings from the active ownership inventory and guards Worker
  modules against their return; A260 corrects the architecture map and
  owner-selected acceptance criteria; A261 removes the retired provider from
  the agent Skill and corrects its tests. Cached old tool names still receive
  `PROVIDER_RETIRED`; owner-scoped historical records remain readable. The
  code-and-Skill revision `103f7f06009753499ef07ab56e9b4cee9c23f0d1` passes all
  nine exact-head checks (Actions runs `46552770093`, `46552770097`,
  `46552770108`). Local verification: Python suite 733 passed, 1 skipped, 5
  subtests; operator Skill contract tests 5/5; Sites suite 264; D1 forward-
  migration validation, build, artifact validation, and `git diff --check` pass.
  PR #81 remains Draft, unmerged and undeployed.
- **Previous PR head:** `df58c05f58b4c70d1351f0cd52cb3447d6c41842` added A262,
  making `training_status` and `training_list` use one persisted-state
  projection. Exact-head CI passes all nine checks (Actions runs
  `46554035212`, `46554035238`, `46554035252`). Sites suite: 265 passed;
  Worker graph: 98 runtime modules, acyclic; D1 forward-migration validation,
  build, artifact validation, and `git diff --check` pass. Independent
  read-only review found no significant or moderate issues. No live run was
  read or modified, and this source change has not been deployed.
- **Previous product-code revision:** `c88414bd786ac45f1d4067ab1fa28fc4c8fffaf5` adds A263,
  keeping the terminal-state set private to the projection module and exposing
  only a boolean predicate to persistence code. The 265-test Sites suite,
  migration checks, build, artifact validation, and Worker graph pass. A second
  independent read-only review confirmed the API removes the mutable-set
  concern without changing state semantics. All nine exact-head checks pass
  (Actions runs `46554705122`, `46554705196`, `46554704944`).
- **Previous product-code revision:** `7eb41b47d2dce2535519bc3cb2e7e0c2eb19726d` adds A264,
  fixing the persisted admission-rejection mismatch so `training_status` and
  `training_list` both report `blocked` with the same bounded reason. Sites
  suite: 266 passed; D1 migration validation, build, artifact validation, and
  Worker graph pass. Independent review found no blocking issues. All nine
  exact-head checks pass (Actions runs `46555641932`, `46555640599`,
  `46555640648`). No live run was read or changed; production still requires
  deployment and a fresh owner-scoped reconciliation to resolve old records.
- **Latest product-code revision:** `411e9accb93ce53ac94ccae0d25b14cbb124734c` adds A265,
  preserving persisted rejection codes in the status envelope's
  `blocking_reason` and explanatory summary. Sites suite: 266 passed; D1
  migration validation, build, artifact validation, and Worker graph pass.
  Independent review found no issue. All nine exact-head checks pass (Actions
  runs `46556754128`, `46556754106`, `46556754150`).
- **A266 source candidate (reviewed locally):** the full read-only PR review
  found that historical Colab results used a flattened `machine_state` envelope
  that the retired result reader did not decode. The candidate now projects
  only the legacy allowlisted fields after owner-bound run/provider/workload
  and terminal-state checks; result retrieval still requires confirmed cleanup
  and does not contact Colab. The new fixture covers successful retrieval,
  cleanup denial, run-ID mismatch, allowlist behavior, and no provider call.
  Focused lifecycle tests pass (8), full Sites suite passes (267), and D1
  migration validation, build, artifact validation, and `git diff --check`
  pass. Independent re-review found no remaining issue. Pushed to PR #81 at
  `4d93f636d7527739ee6dd0f50f103a77e407f47c`; all nine exact-head checks pass
  on its documentation-only descendant `651f63f7c555717febb2256ec1c50ce6aa8dcf2a`
  (Actions runs `46557781525`, `46557781556`, `46557781658`). The candidate
  remains undeployed.
- **A267 source candidate (in review):** `experiment_list` now shares A266's
  legacy envelope decoder with `experiment_result` and reports results as
  available only when cleanup is confirmed. A migrated-D1 test covers both
  confirmed and unknown cleanup. Focused list/result integration tests pass
  (17); full Sites suite passes (268), D1 forward-migration checks, build,
  artifact validation, and graph validation pass. Independent read-only review
  found no issues. All nine exact-head checks pass at source head
  `7abcb7bc491da4cdbde1cf977381df59a5ab6865` (Actions runs `46558789943`,
  `46558789971`, `46558789973`). No provider or live production state was
  contacted or changed.
- **A268 documentation candidate (in review):** corrected the architecture
  map and index so they no longer describe retired Colab OAuth/hosted MCP as
  active. The historical provider spec was condensed from 278 lines of
  implementation instructions to the retirement rationale and preserved
  history, and old Colab ADRs were marked superseded/archival, so the docs do
  not invite OAuth or route reactivation. Current provider paths remain Modal,
  Kaggle, Hugging Face Hub/ZeroGPU, and RunPod. Independent review found no
  remaining active setup guidance in the source-spec/index/map or old ADR
  labels. Independent follow-up review found no remaining active setup
  guidance. Exact-head CI passes all nine checks at `dba03606`
  (Actions runs `46560892782`, `46560892619`, `46560892600`). The Sites suite
  remains at 268 passed; changed architecture/status Markdown relative links,
  and `git diff --check` pass. A268 is complete in source; PR #81 remains
  Draft, unmerged, and undeployed.
- **Independent Security Review:** not completed. The Codex Security diff-scan
  launcher rejected the exact commit-range scan on both the linked worktree and
  a clean local clone with `Review changes requires a non-bare Git worktree
  with a resolvable HEAD`, despite setup validation and resolvable Git refs. No
  independent review result is claimed; PR #81 remains a Draft and is not
  eligible for release on this evidence alone. A separate read-only review of
  commits `97497a38..a93efad2` found no issues in the documentation and Colab
  setting guard, and an independent review of A261 found no issues in the Skill
  changes. A278 and A279 also received scoped independent read-only reviews
  with no significant issues; none of these are a full PR Security Review.

- **Latest PR #72 source:** open at exact head
  `eac60eaa6bfbf0088a5a9392ece840a17afa8810` (`codex/training-cleanup-reconcile`),
  targeting `codex/gpu-control-refactor-stack-07`. The retirement and
  training-observation changes are a separate draft candidate in PR #81. Check
  live GitHub for later changes before relying on this snapshot.
- **Parallel PR #82:** open Draft at
  `c9562ce0fa808db090f9f582e0f50f9a3cdaabe3`, based on
  `codex/gpu-control-refactor-stack-07`; all nine exact-head checks pass. It is
  a separate architecture candidate and includes neither PR #72 nor PR #81.

- A225 `3090049d` separated OAuth client registration and metadata from consent
  and token exchange; all 296 Sites tests and exact-head checks pass. See
  [ADR 0108](architecture/decisions/0108-sites-mcp-oauth-client-registry.md).
- A224 `92847ac4` moved experiment tool membership and provider lifecycle
  selection into `experiment_tool_dispatch.js`, leaving MCP transport dispatch
  responsible for authentication and tool-family routing. All 296 Sites Worker
  tests and all nine exact-head checks pass. See [ADR 0107](architecture/decisions/0107-sites-experiment-tool-dispatch.md).
- A223 `f32dbbf5` separated delegated status/cancel/artifact routing from
  prepare/submit and gave Modal GPU active-lease writes a guarded owner. All 296
  Sites Worker tests and all nine exact-head checks pass. See [ADR 0106](architecture/decisions/0106-sites-delegated-operation-routing.md).
- A221 `bab6278b` centralized RunPod account lease orchestration. Its local
  suite passed (729 passed, 1 skipped, 5 subtests) and all exact-head checks
  passed: CI `46471352183`, Gateway `46471352164`, and Project bridge
  `46471352178`. See [ADR 0104](architecture/decisions/0104-gateway-runpod-account-lease-coordinator.md).
- A220 `9e13003e` moved provider evidence polling and signing out of Worker;
  its local suite passed (728 passed, 1 skipped, 5 subtests) and all exact-head
  checks passed: CI `46469775759`, Gateway `46469775622`, and Project bridge
  `46469775567`. See [ADR 0103](architecture/decisions/0103-gateway-provider-evidence-collector.md).
- A219 `9c306bc3` separates Gateway queued submission and claimed-run recovery
  while preserving `Worker.tick()` as scheduler root. Its local suite passed
  (727 passed, 1 skipped, 5 subtests), and all exact-head checks passed: CI run
  `46468362656`, Gateway run `46468362708`, and Project bridge run
  `46468362706`. See [ADR 0102](architecture/decisions/0102-gateway-worker-lifecycle-stages.md).
- **Source:** PR [#72](https://github.com/Unjuno/gpu-control/pull/72) is open,
  targets `main`, and is unmerged. Its latest architecture source batch is
  A218, which gives RunPod REST v1/v2, inventory, and reconciliation
  mapping-shape validation one owner while preserving RunPod errors at each
  boundary. Local verification passes (726 passed, 1 skipped, 5 subtests), and
  source-head CI `46464758793`, provider/Gateway `46464759093`, and Project
  bridge `46464758824` pass; follow-up CI `46465654917`, provider/Gateway
  `46465654998`, and Project bridge `46465654930` also pass. A217
  gives RunPod catalog offer parsing one owner while preserving distinct
  GPU-wide and exact-datacenter availability policies; its source-head checks
  also pass. A216 is documentation-only and corrects merged-source versus hosted-release
  wording. A215 consolidates v1/v2 normalized inventory probes while retaining
  compatibility aliases and rejecting incomplete inventory. Its exact-head
  checks pass. A214 (`087cce4c`) validates normalized Pod evidence through the
  active adapter so v1 and v2 network-volume shapes remain distinct. Its source and
  documentation checks pass (722 passed, 1 skipped). A213 (`2df9edb5`)
  separates catalog price evidence from REST v2 Pod payload and response
  composition while retaining compatibility entry points;
  its source and documentation exact-head checks pass. A212 (`1e41e0f7`) moved
  shared image/completion evidence and
  normalized status translation out of the REST v2 module while preserving
  identity-compatible v2 import paths. Its source and documentation checks
  pass. Follow-up `285d6777` restores the existing validation error text and
  adds an exact regression; the full Python suite passes locally (719 passed,
  1 skipped, five subtests). Exact-head CI `46454228181`, provider/Gateway
  `46454228290`, and Project bridge `46454228315` all pass. A211 (`be69342b`)
  gives the shared lifecycle a normalized client contract; its source and
  documentation exact-head checks pass. A210
  (`5b9541e1`) moves the shared RunPod exception to a provider-neutral owner
  while retaining `RunPodV2Error` as an identity-preserving alias; all source
  and documentation exact-head checks pass. A209 (`975b44c4`)
  gives the shared RunPod lifecycle a version-neutral `RunPodAdapter` owner;
  its full Python suite and exact-head checks pass. A208 (`e2621304`)
  centralizes Colab run-owned runtime/session resource naming and validates
  unchanged names against the provider contract. All 296 Sites tests, Worker
  build, artifact validation, and its exact-head checks pass.
  A207 (`e52c9721`) checks Modal commit validation against the shared
  cross-runtime lowercase-hex vectors. The A206 implementation centralizes
  Modal Git commit-SHA syntax across control modules and provider runtime.
  Targeted Modal tests and all 295 Sites tests pass locally. All three
  exact-head checks pass for A207 at `77a728ce` (CI `46443938828`,
  provider/Gateway `46443938865`, Project bridge `46443938833`). All exact-head
  checks also pass for A206 at `275d0668` (CI
  `46443111712`, provider/Gateway `46443111630`, Project bridge `46443111460`);
  no independent review is claimed for A206/A207. A205 gives registered
  Orbitune source-SHA
  validation one owner across
  Kaggle staging, ZeroGPU staging and standalone template rendering. Focused
  Modal/Gateway tests pass; all three exact-head checks pass (CI `46437743877`,
  provider/Gateway `46437743741`, Project bridge `46437743801`) and exact-source
  Codex review found no major issues. A204 normalizes shared Kaggle/Hugging Face
  source identity in the workload registry while preserving generated runtime
  contracts. Its focused tests, full 295-test Sites suite, Worker build and
  artifact validation pass locally; all three exact-head checks pass at source
  `09e400d0`, and exact-source review found no major issues. A203 removes the
  duplicate Modal Python lifecycle-state module.
  All three exact-head checks pass (CI `46432449046`, provider/Gateway
  `46432449176`, Project bridge `46432449061`), and exact-source Codex review
  found no issues for `d40207d5f9fd80f3613d4fa69f60d35ab5fecf78`. A202
  removes an identical-branch duplicate read in Colab operation recovery; its
  local validation, all three exact-head checks, and exact-source Codex review
  pass at `313ff4d645f165ddfa00c4bbcbe980f10140c2ba`. A201 fixes a
  review-discovered Colab execution lease expiring during slow runtime startup;
  its review and CI pass. A200 removed RunPod timestamp
  forwarding facades while retaining domain-specific parse errors; its review
  found the A201 lease issue, and the follow-up source review and CI pass. A199 gives
  default RunPod wall-clock access one owner while
  preserving injected clocks and existing error behavior. All nine exact-head
  checks pass at `1cf71d6d0e54b2c67a0c9c98b1eb0b912a1e4d89`; independent Codex
  review found no major issues.
  A198 gives RunPod REST v1/v2 Pod ID validation and path encoding one owner
  while preserving the provider error contract. Focused local tests pass and
  its exact-head CI and review are green.
  No provider, credential, budget, admission, or deployment state changed.
  A196/A197 centralize owner-selected Sandbox handle validation and keep the
  Modal worker's private `claimed` journal state behind the public `queued`
  run contract. Their focused tests pass, and the follow-up independent Codex
  review found no remaining issue. Latest prior source was
  `e457987efc7803bf721e3d6c908d392b08cfe81d`; all nine exact-head checks passed:
  CI `46422873986`, provider/Gateway contracts `46422873844`, and Project
  bridge `46422874020`. A195 centralized shared signed-envelope canonicalization
  and Ed25519 verification while leaving paid authorization and provider-credit
  policies separate. Its focused suite passes 69/69; implementation source is
  `23587a5a56faf3e4fe3fe63e71c8c2e5c75f7240`, followed by architecture-guard
  fix `fb943868faa4a31032014de6cf0d3d73840b9b91`. All nine exact-head checks
  passed at `fb943868`. A194 added signed candidate/result
  verification, provider evidence, and fail-closed free-provider inventory
  tests to CI. Its focused suite passes 36/36 at
  `791268da83f95ed07993e4167121dc4683a90555`. A193 added core Gateway
  heartbeat, client-IP, provider-registry, and extension contracts; its focused
  suite passes 26/26 at `b962a1150cc92907bec3e86ad80ecdae7162a245`. A192 separates
  Gateway readiness tests from MCP/OAuth
  authentication tests and adds both to CI; its focused suite passes 34/34 at
  `d236b0d2a106b1aaab41035eea8ea648dcff2f6d`. A191 is at
  `2c73ee89683f0252c64b31f7c598c3259c4bec53`. A191 verifies that a
  missing RunPod account-lease row stops reconciliation before provider
  operations. A190 (`479169c64ae7eb7a9cc76eb6e14114cbc9bde896`) separates
  artifact capacity probe/CLI tests from systemd unit contract tests without
  changing runtime behavior. A189 (`4e2873ae8a26ee4f1298a7700bf8ee15a0e0fefc`)
  journals and single-flights Colab execution, fences stale requests, and turns
  ambiguous or untrusted receipts into cleanup-bound uncertain results instead
  of replaying user code. The current Worker graph remains acyclic at 105
  runtime modules. A182 separates GitHub App
  installation API operations from owner-bound connection state. A181 isolates
  the GitHub user OAuth protocol and its client configuration from lifecycle
  orchestration. A180 isolates GitHub App RSA PEM parsing and
  bounded JWT signing behind the existing connection API.
  A179 gives GitHub user-token encryption one module owner while preserving its
  ciphertext and storage contract. A178 extends the workload
  package-boundary guard through one level of simple loader aliases. A177
  detects literal `importlib.import_module` and `__import__` calls. A175
  validates optional provider cleanup claims against
  generated states at the Observation boundary and rejects malformed result
  containers. A174 makes the packaged runtime
  consume generated lifecycle states instead of maintaining a duplicate
  hard-coded state set. A173 adds a Python AST
  rule preventing workload payloads from importing control-plane packages.
  A172 moves Gateway registry, worker, and quota inventory imports to the
  canonical Sites-owned provider runtime, retaining identity-preserving legacy
  import shims. A171 moves MCP tool listing, scope visibility, compatibility
  aliases, and protocol-version negotiation tests into a protocol-focused
  module without changing runtime behavior. A170 centralizes the
  three RunPod cleanup-receipt variants while preserving distinct provider
  evidence and existing persisted rows. A169 moves Kaggle subprocess
  environment and credential-boundary tests next to the canonical Modal
  provider runtime; Gateway compatibility tests no longer own Modal behavior.
  A168 removes an unused Modal provider artifact type; the Gateway's used byte
  payload type remains. A167 shares provider observation acceptance cases
  between Modal translation and Worker persistence while retaining
  independent trust-boundary checks. A164 gives the
  version-2 provider-adapter plan's top-level field set one generated authority
  shared by Worker and Modal; both reject missing or unknown fields. Nested
  provider-specific live evidence remains adapter-owned. A165/A166 run shared
  shape and value-policy cases against Worker and Modal, including workload,
  manifest, cost, runtime, fallback, and parameter mismatches. Prepare and
  submit now accept the same bounded zero-cost decimal forms. A161 defines one
  generated private-artifact reference contract consumed by the Worker,
  Modal adapter, and provider runtime. A162 generates the legacy Gateway
  workload schemas from that contract and guards the separately pinned
  ZeroGPU Space copy with conformance tests. A160 generates the provider
  catalog into Modal as well as Worker, derives Modal capability
  projections from the shared provider/workload sources, and routes provider
  operations through one backend resolver. A159 defines one versioned HTTP
  error/status contract and rejects undocumented remote errors. A157-A158 generate shared run and cleanup-state vocabularies; A156 makes
  the MCP result fixture the JSON Schema itself; A155 shares provider-prepare
  conformance vectors across Worker and Modal Python. A148-A150 validate
  delegated result envelopes and centralize Worker envelope rules.
  See
  [`refactoring-progress.md`](architecture/refactoring-progress.md) for batch
  evidence and [`refactoring-backlog.md`](architecture/refactoring-backlog.md)
  for remaining work.
- **CI:** all three exact-head checks pass for A205 source
  `caf6746838cda332b6e918c76913bf8da4771c3f`: CI `46437743877`,
  provider/Gateway contracts `46437743741`, and Project bridge `46437743801`.
  Exact-source Codex review found no major issues. All three exact-head checks pass for A204 source
  `d40207d5f9fd80f3613d4fa69f60d35ab5fecf78`: CI `46432449046`,
  provider/Gateway contracts `46432449176`, and Project bridge `46432449061`.
  All three exact-head checks pass for A202 source
  `313ff4d645f165ddfa00c4bbcbe980f10140c2ba`: CI `46430941268`,
  provider/Gateway contracts `46430941148`, and Project bridge `46430941088`.
  All three pass for A201 source `2dbc574adf4a32b54ba5d7525aa306d44c4d0d18`:
  CI `46429371870`, provider/Gateway contracts `46429371755`, and Project
  bridge `46429371902`. All three pass for A200 source
  `e1d4133e19e585110e4f442ca67780a765aec2fa`: CI `46428047580`, Project bridge
  `46428047559`, and provider/Gateway contracts `46428047594`. A199 source
  `1cf71d6d0e54b2c67a0c9c98b1eb0b912a1e4d89`
  passes all nine exact-head checks: CI `46426112061`, provider/Gateway
  contracts `46426112675`, and Project bridge `46426112190`. A198 source
  `0f99ca9cc33fca9ffa3c48abde16b1905b90c166` passed all nine
  exact-head checks: CI run `46424663692`, provider/Gateway contracts run
  `46424663664`, and Project bridge run `46424663637`. The focused package
  boundary, Pod ID owner, RunPod v1/v2, and reconciliation tests pass locally.
  A196 source `9815931b1d6d3f28bc0f4a018570ed3074fb17c7` passed all
  nine exact-head checks: CI `46422166309`, provider and Gateway contracts
  `46422166380`, and Project bridge `46422166473`. A197 source
  `e457987efc7803bf721e3d6c908d392b08cfe81d` passes all nine: CI `46422873986`,
  provider and Gateway contracts `46422873844`, and Project bridge `46422874020`.
  A195 exact-head checks all pass at
  `fb943868faa4a31032014de6cf0d3d73840b9b91`: CI `46420064549`, provider and
  Gateway contracts `46420064558`, and Project bridge `46420064631`. The
  focused signed-authorization suite passes 69/69. A194 exact-head checks pass
  at `791268da83f95ed07993e4167121dc4683a90555`: CI `46417850307`, provider and
  Gateway contracts `46417850022`, and Project bridge `46417850066`. The
  focused signed-evidence/inventory/module-contract suite passes 36/36. A193's
  focused Gateway boundary/module-contract suite passes 26/26. A192's
  focused authentication/readiness/module-contract suite passes 34/34. A191's
  exact-head checks all pass at
  `2c73ee89683f0252c64b31f7c598c3259c4bec53`: CI `46415129073`, provider and
  Gateway contracts `46415128835`, and Project bridge `46415128911`. Its full
  Sites suite passes 294/294 locally; focused RunPod lifecycle/MCP error tests
  pass 19/19. A190's focused deployment/capacity/module-contract suite passes
  18/18. A189's full
  Sites suite passes 293/293 locally; focused Colab tests pass 14/14, and D1
  migration replay, Worker build, artifact validation, and `git diff --check`
  pass. A178 source and its separate documentation commit passed all nine
  exact-head checks. All nine checks pass for A179 source commit
  `fba1c4ba821c8b0ec9557b8336cd9088e221f54a`: CI `46400323334`, provider and
  Gateway contracts `46400323226`, and Project bridge `46400323419`. A179's
  full Sites suite passes 285/285 locally; graph covers 100 modules/378 edges.
  All nine checks also pass at documentation head
  `19fa305542f5bbf7bb4df4c7076dcf963424077b` containing A180: CI
  `46401455077`, provider/Gateway contracts `46401455038`, and Project bridge
  `46401455065`. All nine checks also pass for A181 source commit
  `7592da84d67c3e37ffb20b3599dc5f9f8edf77f1`: CI `46402881235`,
  provider/Gateway contracts `46402881197`, and Project bridge `46402881339`.
  All nine checks pass for A182 source commit
  `8265a292d41bd3121463ea5339b227a5b7d61179`: CI `46403909328`,
  provider/Gateway contracts `46403909331`, and Project bridge `46403909353`.
  Its full Sites suite passes 285/285 locally; Worker
  graph is acyclic and reachable across 104 modules/388 edges, build copies all
  modules, and artifact validation and migration replay pass.
  A180's full Sites suite passes 285/285 locally; Worker
  graph is acyclic and reachable across 101 modules/380 edges, build copies all
  modules, and artifact validation and migration replay pass. A181 has been
  pushed at `7592da84d67c3e37ffb20b3599dc5f9f8edf77f1`; its exact-head CI
  passes all nine checks. Its full Sites suite passes 285/285 locally; Worker
  graph is acyclic and
  reachable across 103 modules/384 edges, build copies all modules, and
  artifact validation and migration replay pass. A178's
  package-boundary suite passes 18/18 locally. A175's provider-runtime
  and packaging tests pass 28/28; the full Sites suite passes 282/282.
  Complete Modal pytest collection is not available locally because the
  `modal` package is absent. The Gateway Kaggle
  suite could not be collected locally because `jwt` and `pydantic` are absent;
  its exact-head Gateway CI job passed. Worker build, artifact validation, and
  `git diff --check` pass.
- **Review:** PR #72 remains open and unmerged. Exact-source Codex reviews of
  A203 `d40207d5f9fd80f3613d4fa69f60d35ab5fecf78`, A202
  `313ff4d645f165ddfa00c4bbcbe980f10140c2ba` and A201
  `2dbc574adf4a32b54ba5d7525aa306d44c4d0d18` found no issues. The A200 review
  `e1d4133e19e585110e4f442ca67780a765aec2fa` found a P2 in the Colab lease;
  A201 fixes it, and follow-up review found no issues. A199
  independent Codex review found no major issues for exact source head
  `1cf71d6d0e54b2c67a0c9c98b1eb0b912a1e4d89`. A198 independent Codex review
  found no major issues for exact source head
  `0f99ca9cc33fca9ffa3c48abde16b1905b90c166`. Independent Codex review of
  A196 found one P2 public-state contract mismatch; A197 fixed it, and review
  of `e457987e` reports no remaining findings. This is a code review result,
  not a full-PR Security Review or GitHub approval.
  The Codex Security diff-scan launcher
  could not bind to this worktree (`Review changes requires a non-bare Git
  worktree with a resolvable HEAD`), although local Git resolves the non-bare
  worktree and exact commit range. Earlier independent read-only Security Reviews
  of A148, A149, and A150 found no actionable findings; these batch reviews are
  not a GitHub PR approval or a full-PR review. No independent review is
  claimed for A153-A182.
- **Deployment and provider state:** PR #72 has not been merged or deployed.
  The last recorded live Site/provider refresh is dated 2026-11-29: production
  Sites was active with MCP enabled, but the GitHub App was not configured for
  owner-selected repositories. That live state has not been rechecked on
  2026-11-30 and must not be inferred from source, CI, or GitHub MCP access.
- **Release work still required:** complete the repository-required PR review
  and approval, merge the reviewed source, deploy the matching Site/migrations,
  and verify a fresh authenticated client journey through owner isolation,
  result retrieval, artifact integrity, and confirmed cleanup. No current
  release claim follows from these source and CI checks alone.
- **Scope of this refresh:** GitHub CLI authentication, PR source-control,
  architecture, local test/build, exact-head CI, and PR review state were
  checked. The architecture graph map was re-measured at A182 source
  `8265a292`; its 44/166 core, 40/101 Gateway, and 104/388 Worker
  module/edge counts are recorded in the map.
  No provider API, credentials, admission, budget, deployment, or experiment
  was accessed or changed.

The dated checkpoints below are retained as historical evidence. Their PR,
deployment, account, provider and billing observations are snapshots, not
current-state claims.

## Earlier source/release checkpoint — 2026-11-29

This is a dated snapshot from an earlier refresh on the same day. Its changing
PR, deployment, account and provider observations are not the current-state
authority; use this document's top section and refresh live systems before
making a release decision.

- **Product requirement:** the owner wants to use experiments from ordinary
  ChatGPT conversation while ensuring nobody else can spend the owner's
  provider credentials or GPU budget. A public Site URL is acceptable; public
  visibility must not grant MCP execution authority.
- **GitHub source:** PR #70 is merged into `main` at
  `7c4ea0b0649c8b87ab0b92b6dc5eb528f84726cb`. PR #73 was squash-merged into
  the PR #72 branch. PR #72 is open against `main`. Its RunPod cancellation,
  budget-projection, and GitHub setup guidance source batch is commit
  `32955b4c4ab9e0eacd49fc9c0c43596e365bb570`; exact-head CI run 1127 and
  Project bridge run 923 passed. A subsequent docs-only status refresh is
  commit `ba8dccc1643775eebe77ba251fc6fe074e72c570`; its exact-head CI run 1128
  and Project bridge run 924 passed. The latest docs-only source/status
  distinction is commit `f86ae728c3264fb00b5930de464bba161f409511` (CI 1129,
  Project bridge 925). The follow-up release-evidence refresh is commit
  `0c377b5f5a374bbdb0aea498235d94d7fa6108be` (CI 1130, Project bridge 926).
  The new unreachable-module guard is source commit
  `1e97590e644b2176e00840a681834514eb124154`; its exact-commit CI run 1131 and
  Project bridge run 927 passed. A44 then centralized the runtime reachability
  predicate in `c93d4fd1a02241b2c799351d43fc667f236fe679`; exact-head CI run
  1133 and Project bridge run 929 passed. Docs-only head
  `8f381a0541546eb001d75dee6e2c5601da26454c` also passes exact-head CI run 1134
  and Project bridge run 930. Live evidence refresh
  `bd2b4e1f0a4e9c2d80d2b53aa7a5dae5baf459e9` passes exact-head CI run 1135 and
  Project bridge run 931. The A45 test-contract refactor is pushed in commit
  `3ca5111bacbaf1c6d0539687a8f58bf56a14373b`; its exact-head CI run
  46234665637 and Project bridge run 46234665634 pass. Read-only Security
  Review found no actionable issue in that test-only batch. The follow-up
  helper adoption is commit `4147ee5891285edaf64616b5166d1aa756ab33ad`, with
  exact-head CI run 46235132007 and Project bridge run 46235132009 passed.
  Local validation passes 247 Worker tests,
  42 focused owner-registration/MCP contract tests, the 86-module acyclic
  architecture check, Worker build, artifact validation, D1 forward migration
  replay, five operator-Skill tests, and `git diff --check`. GitHub has no submitted
  reviews for PR #72. Protected `main` requires approval from someone other
  than the latest pusher; the previous merge attempt was rejected. The latest
  RunPod, capability, and GitHub setup changes have not received an exact-head
  independent security review. An earlier Codex review-summary comment names
  commit `a8681b1`, not this exact head.
- **Live Sites release:** Sites reports active Version 95, deployed
  successfully with MCP enabled, at environment revision 69. Its source
  provenance SHA is `1910c7cf70c337386791eba0fbd5ebcf384c7b06`; Sites uses a
  separate source history from `Unjuno/gpu-control`, so this SHA is not a
  GitHub PR or `main` proof. No deployment of PR #72 was made.
- **Live owner boundary:** the Site is in `public` access mode, with one
  explicitly allowed account and zero external visitors. The authenticated
  ChatGPT MCP reports `allowed_owner_count=1` and the current owner authorized.
  An unauthenticated direct `tools/list` POST carrying the actual owner account
  ID in `oai-authenticated-user-id` returned HTTP 403 (17-byte response). This
  proves rejection of a direct header forgery at the live Site; denial from a
  genuinely separate signed-in ChatGPT account and post-revocation behavior
  remain unverified.
- **Latest authenticated chat check (2026-11-29):** a fresh read-only
  `experiment_capabilities` call reports `owner_access.configured=true`, one
  allowed owner, and `current_owner_authorized=true`. A separate
  `github_connection_status` call returns `GITHUB_APP_NOT_CONFIGURED` and
  `connected=false`, so owner-selected repositories are not yet a usable
  general training path. Sites production environment revision 69 has none of
  the seven required GitHub App/OAuth/encryption settings. A fresh read-only
  `experiment_list` shows the latest five runs as cancelled, with cleanup
  confirmed and no result available; this check did not prepare or start a run.
  Version 95's tool response did not include the setup URL now returned by the
  source candidate, so the improved setup guidance is not deployed. Registered
  Kaggle and Hugging Face fixed workloads remain available; this check did not
  prepare or start a run.
  The same capability response reports Modal GPU as disabled at the provider
  level while the nested Modal budget row says GPU admission is enabled; the
  owner-selected Modal budget projection says `unavailable` while the top-level
  provider policy says `ready`. These contradictory live projections confirm
  that the A42 source correction is not deployed. A read-only `training_list`
  found four older MAP-44M runs;
  status reads reported two succeeded with GPU evidence and two failed, but
  cleanup was `unknown` for all four. No new run was started. The live status
  response exposed checkpoint metadata and a provider download locator while
  cleanup was unknown. The current PR candidate now suppresses all provider
  result fields until cleanup is confirmed; this fix is not deployed.
- **Live capability boundary:** registered Kaggle and Hugging Face workloads
  are enabled with no paid fallback. RunPod is configured for its fixed
  registered workload, but the overall paid execution mode remains parked; its
  `$1/run` Sites reservation is not a provider billing hard cap. Modal CPU is
  enabled with a `$0.01` Sandbox ceiling (control function fees are separate).
  Modal GPU is disabled for the provider route. Owner-selected GitHub
  training is blocked by `GITHUB_APP_NOT_CONFIGURED`; Colab is not configured
  or connected. No new experiment, provider health probe, credential change,
  budget change, admission change, or deployment occurred during this refresh.
  The capability response's top-level Modal GPU gate and nested adapter budget
  gate disagree; use the owner-selected readiness blocker as the effective
  decision. The current PR candidate removes duplicate adapter budget fields
  and separates the readable provider budget policy from whether the missing
  training profile fits it; this projection fix is not deployed.
- **Hosted data:** the live D1 overview includes OAuth, owner identity,
  authorization, training, provider budget and lease tables, including tables
  introduced by the current migration series. This checked table presence only;
  no rows or migration ledger were read.
- **Completion gaps:** the live GitHub App is unconfigured and the owner's
  GitHub connection is therefore unavailable; configure and verify the
  owner-selected source path and intended provider admission under the
  repository's parked-mode gates. Independently review the exact PR #72 head,
  satisfy protected-branch review, then publish matching source to Sites and
  test ordinary-chat prepare/submit/status/result/artifact/cleanup. Verify
  denial from another signed-in ChatGPT account before claiming cross-account
  isolation. Keep the current release evidence separate from the older dated
  snapshots below.
- For module ownership, duplicated contracts, state authority and remaining
  refactoring work, see [the repository architecture map](architecture/repository-map.md)
  and [the prioritized backlog](architecture/refactoring-backlog.md).

The dated entries below are historical snapshots. Their deployment versions,
provider configuration, costs and readiness must not be treated as current
without a fresh live check.

## Sites v46 four-provider control plane — 2026-11-21

- Production Sites v46 deployed successfully at
  `https://gpu-control-sites.unjuno.chatgpt.site` with MCP enabled. The exact
  Site source commit is `b425de54315dedb88a0303d5cce2f47a3e026834`.
- Hosted D1 applied migrations through `0017_free_provider_policies.sql`.
  `provider_free_policies` contains independent Kaggle and Hugging Face rows
  with `max_cost_microusd=0` and `paid_fallback_allowed=0`.
- A live owner-authenticated `experiment_capabilities` call reports exactly
  Modal, RunPod, Kaggle and Hugging Face. Modal CPU is enabled. RunPod is
  unconfigured and closed. Kaggle and Hugging Face are unconfigured and closed
  until the authenticated Modal adapter is deployed.
- Railway, Vercel, Neon, an external PostgreSQL database and a separately
  hosted Gateway are not part of the production execution path.
- GitHub PR #68 head `6bb16a5ed44a0237717e7459d51a98d9372af69a`
  has seven successful exact-head checks. Local root tests at the preceding
  runtime head reported 599 passed, 1 skipped and 5 subtests; the Site Worker
  reported 63 passed and the adapter core reported 5 passed.
- The current independent diff security review is **not complete**. The Codex
  Security scanner rejected both the linked worktree and a normal temporary
  clone with `Review changes requires a non-bare Git worktree with a resolvable
  HEAD`. The older sealed scan does not cover this final head.
- No new provider credential, RunPod Pod, Kaggle run or ZeroGPU run was created
  during this checkpoint. Completion still requires adapter credentials,
  bounded live Kaggle/HF canaries, RunPod completion-transport acceptance and
  canary, cross-account denial, cleanup evidence and exact-head independent
  review.

Operational setup, rotation, removal, emergency stop and the first ChatGPT
verification prompt are in [ChatGPT Sites setup](CHATGPT_SETUP.md).

## Earlier live owner-only API boundary check — 2026-11-29

- The production Site remains publicly viewable. Its Sites account access
  policy has one owner and zero external visitors; public visibility does not
  grant MCP execution authority.
- Production environment revision 69 sets the secret
  `GPU_CONTROL_ALLOWED_USER_IDS` to the one owner identity recovered from the
  existing owner-scoped D1 records. The secret value is not returned or logged.
  After deployment, the authenticated ChatGPT `training_list` call succeeds,
  verifying the current owner remains admitted. Worker authorization compares
  the platform-authenticated identity to this list before accessing owner data.
- The live training list has three source registrations, all currently marked
  non-executable. The owner-selected repository execution changes in PR #70
  are source-only until the PR is approved, merged and deployed. No GPU or
  provider job was started for this check.

## Modal asynchronous repeat accepted — 2026-11-15

- Sites Version 39 and the matching Modal `unjuno/main` app were published from
  the asynchronous candidate. The owner-confirmed submit returned normal
  `running` state instead of the previous host `INTERNAL_ERROR`.
- Run `9f2c52912b234888b709c7a04bdeb707` succeeded through Modal, produced a
  digest-verified 931-byte R2 artifact, and finished with cleanup confirmed.
  Modal showed the Sandbox `Done` after 575 ms and zero concurrent Sandboxes.
- Both temporary one-hour deployment tokens were deleted; the Modal API-token
  list returned to zero. Usage still displayed `$0.10 / $1` and `$0` charges,
  subject to billing delay. Evidence:
  [Version 39 asynchronous repeat](acceptance/2026-11-15-sites-v39-modal-async-repeat.md).

## Modal recovery candidate verified offline — 2026-11-15

- The unpublished candidate now returns from Modal submit after provider
  acceptance and leaves capture, validation, termination, and cleanup to later
  status calls.
- Injected recovery coverage includes duplicate reservation, lost submit
  response, status timeout, post-horizon absence, provider failure, image
  mismatch, R2/D1 persistence retry, and cancellation/result races. Sites has
  45 passing tests; build and artifact validation pass. Exact-head PR checks
  pass.
- This is offline evidence only. A repeat live run and a bounded live recovery
  drill are still required before recovery/operations acceptance. Evidence:
  [Modal recovery offline matrix](acceptance/2026-11-15-modal-recovery-offline-matrix.md).
- A later read-only ChatGPT tool refresh still reported the fixed route
  available and found no `queued` or `running` record in the latest 50
  owner-visible D1 runs. This did not contact Modal health and is not a
  provider-side orphan inventory.

## Modal CPU vertical accepted — 2026-11-15

- ChatGPT Sites Version 38 completed owner-confirmed run
  `245d034977e5471aa7ec6d1f80f6232f` through the fixed Modal CPU path.
  The result generated `Once upon`, passed all nine workload/isolation checks,
  used no GPU, and ended with cleanup confirmed.
- The complete 931-byte R2 artifact was retrieved and its SHA-256 was
  independently recomputed as
  `86d88aa2593829f818003288b0d48a86807f2161e88cf6b5dd41af2e582325d7`,
  matching the recorded digest. Modal independently displayed the Sandbox as
  `Done`, lifetime 693 ms, with zero concurrent Sandboxes.
- The submit response was ambiguous (`INTERNAL_ERROR`), but no duplicate was
  submitted. Owner list/status recovery reconciled the original run to its
  terminal result, exercising the lost-response recovery path.
- Post-run Modal billing still displayed `$0.10` credits used, `$0` charges,
  and the `$1` Workspace limit. This display can lag final billing. Recovery
  and stability work is next; RunPod/GPU remains parked. Evidence:
  [Modal CPU success](acceptance/2026-11-15-sites-modal-cpu-success.md).

## Sites Version 35 native plan preparation — 2026-11-15

- A fresh goal turn loaded Version 35's updated `experiment_submit` schema,
  including the exact `approved_plan` fields and destructive-write contract.
  The authenticated owner capability call succeeded with Modal configured,
  admission enabled, and the documented CPU, memory, runtime and Sandbox cost
  bounds.
- `experiment_prepare` created a bounded TinyStories one-token plan entirely
  inside ChatGPT, without the separate browser login. The user was away, so the
  exact destructive-write confirmation was not performed and the plan was not
  submitted. No provider health request, Sandbox, RunPod call, GPU allocation,
  or new provider spend occurred.
- A future execution must prepare a fresh plan because this authorization
  window is only 600 seconds. After the plan expired, owner-authenticated
  status returned `RUN_NOT_FOUND` and the run list contained no matching ID,
  confirming that prepare alone created no execution record or provider job.
  Evidence: [Version 35 native plan preparation](acceptance/2026-11-15-sites-v35-native-plan-prepare.md).

## P0 audit and Sites Version 35 — 2026-11-15 08:00 JST

- The repository-wide Codex Security Standard scan completed and sealed at
  Git revision `26c1deff1f73924a3cf88592bdcc8bedf0970285` with zero
  source-backed findings. Live identity, deployment configuration and provider
  behavior remain runtime acceptance gates rather than source-audit claims.
- The reviewed ChatGPT-native approval candidate was pushed to the Site-owned
  source repository as `0eb4fe4ba7dcdc6035af4bdc89f8751b40716538` and
  published successfully as Sites Version 35. The public audience, owner
  allowlist and environment revision 39 were preserved.
- Hosted D1 now exposes `human_authorizations.authorization_source`, proving
  migration `0011` applied. The connected owner can still read capabilities;
  Modal is configured, authorization storage is ready and CPU admission is
  enabled.
- The current conversation retains the old cached submit schema. A fresh
  conversation must verify Version 35's exact-plan destructive confirmation,
  then one bounded CPU run, result artifact, cleanup and budget. No provider
  request or new spend occurred during this publication checkpoint. Evidence:
  [P0 scan and Sites Version 35](acceptance/2026-11-15-p0-scan-and-sites-v35.md).

## ChatGPT-native approval publication — 2026-11-15

- The active PR #68 branch changes the CPU execution flow so `experiment_submit`
  carries the exact plan fields and is marked as a destructive MCP action. Its
  invocation records a short-lived, one-use authorization for the authenticated
  Site owner, avoiding the separate browser sign-in in the intended chat flow.
- Sites Version 35 now publishes this contract from Site source `0eb4fe4`.
  Hosted D1 includes migration `0011`; no health request or Sandbox was started
  during publication. The publishing conversation cached the Version 34 tool
  schema. A later goal turn loaded Version 35 and prepared a plan; the
  destructive confirmation UI remains unverified before the first live run.
- The Site's platform-injected owner identity provenance and authenticated
  cross-account denial remain unverified. Publication does not satisfy those
  runtime gates: the exact ChatGPT tool confirmation UI and a bounded
  end-to-end result/cleanup still require live verification.

## Live recheck — 2026-11-15 05:17 JST

- Sites Version 34 is active with `access_mode=public`, one owner account on
  the MCP allowlist, and no external viewers. ChatGPT capabilities currently
  report the fixed Modal CPU workload configured, admission enabled, and
  provider health deferred until exact-plan owner confirmation. The plan page
  requires ChatGPT sign-in.
- The five Modal failures in the run history were all created on 2026-11-12,
  before the 2026-11-13 Docker `CMD` correction was deployed. The source-level
  explanation is that the old image `ENTRYPOINT` bypassed the fixed bootstrap;
  this is not live-confirmed. No post-correction Modal inference is recorded.
  The newest historical failure has confirmed cleanup but no result artifact,
  and its Modal log query returned no logs.
- The current registered fingerprint is
  `8a786eb77ff845ed053ce939a4f4601705c01defb2b6fab7c1dd804ca04b09c5`; the
  capability response also reports image digest
  `sha256:f0e1bbd44e0bd475dc2f19a548a96e041fc9cb48fc4160d4c0c4de02b0e00541`.
  These registry values do not independently attest the running Modal image.
- Modal billing was checked read-only before deciding not to start another
  provider operation. No budget, payment method, credential, environment
  setting, or provider resource was changed. Control-function charges are not
  included in the per-Sandbox estimate.
- PR #68 head `5b48ba7bd6cfaaf2c361ed0aec909079c2bfb3da` has passing CI and
  Project bridge workflows. The documentation-only diff security scan found
  no issue in changed lines. The separate whole-repository Standard scan is
  still partial, and older public acceptance snapshots and Git history retain
  account-specific billing observations.
- RunPod remains offline-only. No new Sandbox, RunPod call, GPU allocation, or
  training was started during this recheck. A new run still requires owner
  sign-in and confirmation of its exact plan.

## Follow-up status — 2026-11-15 03:29 JST

- Sites Version 34 reports source commit
  `18339d5106ff148d0ec4b3acf8da64791b69d54f`; GitHub's commit API does not
  find that SHA in `Unjuno/gpu-control`. The Site uses a separate Cloudflare
  artifact source branch. Exact parity between the live Worker and reviewed
  GitHub source remains unverified, so the first CPU Sandbox is held pending
  source reconciliation.
- The ChatGPT Sites tool can prepare a registered CPU plan. ChatGPT sign-in
  and exact one-use owner confirmation are still required; no provider health
  request or Sandbox has started. The current confirmation attempt has
  expired, so prepare a fresh plan after sign-in.
- User-authorized testing remains a cumulative allowance through completion,
  not a per-run allowance. The Workspace cap remains `$1`; the per-plan
  Sandbox ceiling is `$0.01`, excluding separately billed Modal control calls.
- No code finding was confirmed in the reviewed Sites authorization, Modal and
  RunPod provider, Python control-plane, or workflow slices. The repository
  scan remains partial. An unauthenticated forged owner-header request
  previously received 401, but authenticated header-spoof resistance remains
  unverified.

## Follow-up status — 2026-11-15 03:27 JST

- The ChatGPT Sites experiment tool successfully prepared a new bounded CPU
  plan. Its confirmation page requires ChatGPT sign-in in the in-app browser;
  no current plan is confirmed, and no provider health request or Sandbox has
  started. Prepare a fresh plan after sign-in if the current one expires.
- The user's testing allowance is cumulative through completion, not per run.
  Keep the existing Workspace `$1` cap and the per-plan `$0.01` Sandbox
  ceiling; separately billed Modal control-function calls remain outside that
  per-plan estimate.
- Local checks passed on source HEAD `ab7124f`: `uv run pytest` reported 588
  passed, 1 skipped, and 5 subtests; Sites `npm test` reported 43 passed;
  `npm run build` and `npm run validate` succeeded. Exact-head CI and Project
  bridge checks for `ab7124f` also passed. This status-only README edit still
  needs its own pushed-head checks.
- Independent source reviews found no confirmed vulnerability in the reviewed
  Sites authorization, Modal/RunPod provider, Python control-plane, or workflow
  paths. Repository-wide scan coverage remains partial. The Sites Worker
  trusts the platform-provided `oai-authenticated-user-id`; an earlier
  unauthenticated forged-header probe received 401, but an authenticated
  forged-header probe or authoritative edge contract remains unverified.
- Exact-owner confirmation is therefore still required before the first fresh
  CPU Sandbox. RunPod/GPU remains parked. Details: [current Site acceptance](acceptance/2026-11-13-sites-v33-live-refresh.md).

## Follow-up status — 2026-11-15 03:06 JST

- Published Sites environment revision 39 with only
  `CPU_WORKLOAD_ADMISSION_ENABLED=true` changed, using saved Site Version 34.
  The deployment succeeded; ChatGPT capabilities now reports `available=true`
  with provider health deferred until exact-plan confirmation. The public Site
  audience and owner allowlist were preserved.
- Prepared the bounded CPU run `aa687747b5474d0192b5cfc6fc6b89a7`; its exact
  plan was not confirmed. This browser required a separate ChatGPT sign-in, so
  the five-minute plan expired without any Modal health call or Sandbox. A new
  plan is required after sign-in; older authorization does not apply to the
  new fingerprint.
- Modal usage immediately before the Site deployment was `$0.10` credits,
  `$0` charges, and a `$1` Workspace limit. RunPod/GPU and paid training remain
  parked; repository-wide P0 security review is incomplete. Details:
  [Sites admission and CPU plan](acceptance/2026-11-15-sites-admission-and-cpu-plan.md).

## Follow-up status — 2026-11-15 02:55 JST

- Deployed candidate `3eb2ab5d218b06c2559fd22088e1a4763fc78521` to Modal
  `unjuno/main` (`gpu-control-sites`). The CLI reported `control_api` deployed
  in 3.268 seconds. No Sandbox, health request, or inference was started.
- The one-hour Workspace API token was deleted immediately after the deploy;
  a fresh Modal token-list page showed **0 tokens**. Modal Usage before deploy
  was `$0.10` credits, `$0` charges, with the `$1` Workspace limit unchanged.
- Admission remains closed. This deploy does not establish post-deploy health
  or successful ChatGPT-to-Modal inference. See the
  [redeploy acceptance record](acceptance/2026-11-15-modal-main-redeploy.md).

## Follow-up status — 2026-11-15 02:39 JST

- The first follow-up docs commit `cc1ee922` exposed one timing-sensitive
  assertion in the Sites confirmation test: it required exactly 300 seconds,
  while the code correctly capped authorization at the plan's expiry and the
  observed integer-second lifetime was 299. The test now checks that the
  authorization expiry equals the plan expiry and is still in the future.
- The Sites Worker suite passes **43/43** locally. Commit
  `9a8adffa8df1509b05d994a23052a7bd760646bc` is pushed to PR #68; exact-head
  CI and Project bridge tests both pass all six CI jobs plus the bridge
  workflow. PR #68 remains Draft with no submitted independent review.
- The live Modal spend/admission snapshot and P0 scan blocker are unchanged
  from the [02:33 JST recheck](acceptance/2026-11-15-budget-and-local-regression-recheck.md).

## Follow-up status — 2026-11-15 02:49 JST

- Local Gitleaks 8.30.1 scanned the current checkout and Git history with
  findings fully redacted: **5** current-tree matches and **12** history
  matches across 1,150 commits. Review of the matched contexts identified
  pinned TinyStories tokenizer digests and test/idempotency/attack-probe
  literals; no current provider credential was identified. This is a secret
  pattern check, not the repository-wide P0 review.
- GitHub API and the logged-in repository settings page show secret scanning
  and push protection enabled, but the dependency graph and Dependabot alerts
  disabled. Code Scanning has no analysis. Main protection enforces admins,
  requires one approval and last-push approval, and requires all six current CI
  checks. A request to enable only the dependency graph and Dependabot alerts
  is pending; security update PRs were excluded. No setting was changed.
- Daybreak is connected, but its scan status reports unavailable because
  credits are exhausted, and none of its listed environments contains
  `Unjuno/gpu-control`. No Daybreak scan was launched. Its results do not
  replace the required Codex Deep Scan, which remains blocked by the managed
  read-only filesystem profile requirement.
- Detailed evidence: [security and provider status recheck](acceptance/2026-11-15-security-and-provider-status-recheck.md).

## Follow-up status — 2026-11-15 02:33 JST

- Rechecked the Modal Workspace Usage Limit page in the logged-in browser:
  `$0.10` credit usage, `$0` charges, and a `$1` Workspace usage limit. This is
  within the user's `$1` aggregate project-testing budget. No payment method,
  spend setting, provider configuration, or admission setting was changed.
- The live ChatGPT capabilities call still reports
  `CPU_WORKLOAD_ADMISSION_DISABLED`, `available=false`, and defers Modal health
  until an exact plan is owner-confirmed. The one-token plan
  `ade7d8e5ce6a4961b16d847c393fd769` was never confirmed or submitted; its
  authorization window elapsed and status now returns `RUN_NOT_FOUND`. No new
  provider health request or Sandbox was made.
- The latest existing Modal-origin attempt remains failed with
  `MODAL_WORKLOAD_EXIT_2`, cleanup confirmed, and no artifact. This does not
  establish the failure cause for the currently deployed candidate.
- Focused local regressions passed: retired Runner route rejection **1/1** and
  Modal bootstrap tests **7/7**. A tracked-source search found no active
  Keychain launcher or personal-host compute Runner implementation; the code
  matches were limited to the inference secret-denylist and the negative
  retired-route test. These local checks do not establish live provider
  acceptance or a repository-wide security clearance.
- The repository-wide Codex Deep Scan remains unstarted. The coordinator
  returned: `Deep Scan cannot safely start a read-only worker: the parent must
  provide a managed filesystem permission profile.` No scan artifacts or
  security clearance were produced. See
  [the live budget and local regression recheck](acceptance/2026-11-15-budget-and-local-regression-recheck.md).
- PR #68 remains open and Draft at this update. Exact-head GitHub Actions for
  commit `8cb4ea87e9157272aa77391d467fbc078a1dfa87` completed successfully:
  Python 3.11/3.12/3.13, Trusted reference container, Sites Worker and D1
  contract, and Project bridge tests. No PR review has been submitted.

## Follow-up status — 2026-11-15

- PR #68 candidate `66010298af1cad4c40a45c0463f7e31e56db5da4` was redeployed
  to Modal `unjuno/main` (`gpu-control-sites`). The CLI reported success in
  3.328 seconds. No Sandbox or post-deploy health request was started. The
  Modal runtime source has no delta from `6a024f5`; this deploy does not resolve
  the observed exit-code-2 failure.
- Modal Usage after deploy showed `$0.10` in credits used, `$0` in charges, and
  a `$1` Workspace cap. The authorized testing budget is `$1` aggregate through
  completion, not per run. The Workspace API-token list was refreshed to 0
  entries after the deploy token was deleted. One earlier token-creation view
  emitted its secret in automation output; that token was not used and was
  deleted. The credential clipboard was cleared after the deploy.
- ChatGPT capabilities still report `CPU_WORKLOAD_ADMISSION_DISABLED`,
  `available=false`, and defer provider health checks until exact-plan owner
  confirmation. New plan `16fc88de7ef44e88957f58ffd8e88035` is pending that
  confirmation. It binds the registered TinyStories 15M workload, prompt
  `Once`, one token, seed `61112`, 30 seconds, CPU-only, no network, 1 core,
  512 MiB, a `$0.0013` Sandbox estimate, and a `$0.01` Sandbox-only ceiling.
  Control-function costs are separate. No run was submitted.
- The latest Modal-origin run remains failed with `MODAL_WORKLOAD_EXIT_2`,
  confirmed cleanup, and no result artifact; the queried Modal Sandbox log view
  returned no logs. RunPod/GPU remains disabled pending live root-signer,
  result-collection, and cleanup acceptance. The repository-wide P0 scan remains incomplete
  because its managed read-only worker cannot start in this session profile.
- See [the dated deployment and plan record](acceptance/2026-11-15-modal-redeploy-and-cpu-plan.md).

## Follow-up status — 2026-11-14 22:50 JST

- Current candidate is PR #68 head `6a024f5b584e85efa93cf6df3cd0fa827f833bc2`.
  All six exact-head GitHub checks pass. Local Python suite: 588 passed,
  1 skipped; Sites Worker/D1 suite: 43 passed. The branch is clean and pushed.
- Independent review found two concrete reliability issues, both fixed in this
  candidate: RunPod account leases could be released while provider creation
  was ambiguous (`5a7f0aa`), and malformed Modal output/stream errors could
  bypass Sandbox termination (`bc1035d`). See
  [Modal capture hardening](acceptance/2026-11-14-modal-capture-hardening.md).
- A further D1/R2 review found a stale Modal `running` row could block the
  single execution slot forever if the Sandbox stayed missing. The candidate
  now retains the slot through a 300-second post-lease grace and releases it
  only after a fresh authenticated Modal 404, with a conditional D1 update and
  cleanup evidence. This code is live in Sites Version 34.
- The Modal app was redeployed to `unjuno/main` from candidate `6a024f5`.
  Sites Version 34 is live at source commit `18339d5106ff148d0ec4b3acf8da64791b69d54f`,
  environment revision 38. `CPU_WORKLOAD_ADMISSION_ENABLED=false` after a
  prepared plan expired without owner sign-in. ChatGPT capabilities were
  verified available at revision 37 with owner-bound, one-use plan confirmation
  and configured 1-core / 512-MiB limits. No inference has been submitted.
- The Modal dashboard shows `$0.10` in credits, `$0` in charges, and a `$1`
  Workspace usage limit. The project test authorization is `$1` aggregate
  through completion; the `$0.01` Sandbox ceiling excludes control-function
  charges.
- A one-hour Workspace API token was used only through ephemeral process
  environment variables for the Modal deploy; it was not written to local
  Modal config or the repository. Its revocation is awaiting the required
  action-time confirmation. The earlier same-name token also remains listed;
  neither secret is exposed in this record.
- Modal dashboard after deploy: `$0.10` of `$1` usage (shown as credits), `$0`
  charges, and a `$1` Workspace cap. The prepared plan expired while the Site
  confirmation redirected to OpenAI sign-in; the gate is closed. No health
  check or Sandbox execution occurred. Owner sign-in must precede a fresh plan.
- Repository-wide Codex Security scan remains partial at 45/335 files, without
  a final report. Independent Sites review found no actionable issue in the
  inspected paths, but separately authenticated account isolation and trusted
  identity-header provenance remain unverified. RunPod/GPU and paid execution
  remain parked.

## Latest hosted state — 2026-11-14

- ChatGPT Sites Version 33 is active at the published URL. The connected owner
  account can read capabilities and owned run history; the persistent Modal
  Proxy Token configuration is present. The Site is publicly reachable, while
  the Worker still applies authenticated owner checks. Each experiment has a
  separate exact-plan, one-use confirmation.
- Sites environment revision 35 sets
  `CPU_WORKLOAD_ADMISSION_ENABLED=false`. Capability reads report the Modal
  provider configured and the authorization store ready, but execution is
  unavailable while admission is closed.
- The Site advertises Modal fingerprint
  `53b5d84a82830a360f1b90bab6087e54723d9db21989ff3fb5440400f3991eec`; the
  current candidate fingerprint is
  `8a786eb77ff845ed053ce939a4f4601705c01defb2b6fab7c1dd804ca04b09c5`.
  Candidate hard limits of CPU `(1.0, 1.0)` and memory `(512, 512)` are not
  live-verified. Five latest Modal-origin attempts failed with
  `MODAL_WORKLOAD_EXIT_2`; the newest has confirmed cleanup and no artifact.
- Modal is usage-billed, not inherently free. Modal's general Starter pricing
  advertises `$30` monthly compute, but this Workspace's dashboard says only
  `$1` of `$30/mo` is currently available and its Credits tab says `$1` monthly.
  Usage & Billing shows `$0.10` in credits used, `$0` in charges, and a `$1`
  Workspace usage limit; at most `$0.90` usage headroom remains under that cap.
  The provider remains classified as paid and credit-eligible. The
  `$0.01` Sandbox ceiling excludes control-function charges. No billing setting
  changed.
- PR #68 is still Draft. Exact-head CI passed, but repository-wide security
  coverage, separate-account denial, Modal deployment/fingerprint matching,
  and successful ChatGPT inference remain open. RunPod/GPU execution remains
  parked and is not wired as a live Sites tool.

## Sites Version 33 approval sign-in fix — 2026-11-13

- Production Site Version 33 is live at
  `https://gpu-control-sites.unjuno.chatgpt.site`, source commit
  `c85fdf7da994ab59b8a19bbb42b2998bc9814e69`, deployment
  `appgdep_6af709c728a08191925d228213edbd03`; MCP is enabled and environment
  revision 34 is unchanged.
- The `/authorize` page now links anonymous visitors to the official
  ChatGPT sign-in route and returns them to the same validated run ID and plan
  fingerprint. A signed-in but non-allowlisted identity receives 403 instead
  of a login loop. The POST confirmation stays same-origin and one-use.
- Site Worker tests passed 36/36; build and artifact validation passed. The
  ChatGPT `experiment_capabilities` operation currently reports the registered
  CPU workload available, provider configured, human-authorization storage
  ready, and admission enabled.
- A direct public authorization-page request returned HTTP 401 both without
  identity and with a forged `oai-authenticated-user-id` header. The edge did
  not accept the caller-supplied identity. A genuinely separate signed-in
  account denial check is still open.
- An exact bounded plan was prepared (`run_id` `851a10287ace484d8f4fb404cd2d5795`;
  TinyStories 15M; prompt `Once`; 1 token; seed 61112; 30 seconds; CPU only;
  Sandbox estimate `$0.0013`, Sandbox ceiling `$0.01`). It expired at
  `2026-11-13T13:05:50Z`. Browser sign-in was not completed, no owner approval
  was recorded, and no provider health call or Sandbox was started. A status
  lookup returned `RUN_NOT_FOUND`, consistent with no submitted run.
- Control-function costs are outside the Sandbox ceiling. Existing credits
  may offset eligible compute but are not a guarantee against charges. The
  previous `$1` Workspace limit was a point-in-time observation and must be
  rechecked before a future run.
- The Sites connector can read capabilities in this ChatGPT conversation, but
  the embedded browser opened a separate OpenAI login page. Complete the
  account sign-in there, then prepare a fresh plan if this one has expired.
  PR #68 is Draft. Site sign-in fix commit `f49988a96e4a65657f67041b90862da6d3aa1319`
  passed all six checks. The PR now mirrors the Site Worker source and
  regression test; production publication still uses the separate Sites source
  repository.
- Supplemental local security scans on Site sign-in fix commit: Semgrep 1.161.0
  scanned 277 tracked files
  with 110 rules and reported one SHA-1 compatibility warning at
  `project_control/runner.py:147`; the code reproduces GitHub Git-blob IDs with
  `usedforsecurity=False`, not a signature. Gitleaks 8.30.1 reported five
  generic-key matches: four pinned tokenizer SHA-256 constants (including a
  generated bundle copy) and one forged authenticated-user-ID test example.
  No credential was verified. These are current-tree checks, not the required
  independent repository-wide Deep Security Scan or complete history audit.
  Codex Security requires a managed read-only profile, unavailable in this
  session. Daybreak had no existing repository environment and returned a
  conflicting exhausted-credit status despite a displayed `$500` allowance;
  no cloud scan was launched. See
  [local security scan](acceptance/2026-11-13-local-security-scans.md).

## Sites Version 32, environment revision 34, and current execution gates — 2026-11-13

## Sites Version 32, environment revision 34, and current execution gates — 2026-11-13

- Production Site Version 32 is live at
  `https://gpu-control-sites.unjuno.chatgpt.site` from Site-source commit
  `7aacaac46a0111621d450c89a85fde7ce8cca6a2`; environment revision 34 and MCP
  are active. D1 contains `modal_authorized_health_checks`, the per-plan
  one-use reservation for separately billed Modal health diagnostics.
- The Worker requires the exact owner-confirmed `run_id` and plan fingerprint
  for a standalone Modal health call, checks unexpired unconsumed authorization,
  requires admission enabled, and reserves both a workspace cooldown and a
  unique plan row before calling Modal. No health call is made when admission
  is closed. The exact-plan confirmation remains one-use and expires within
  10 minutes.
- CPU admission is enabled for the fixed registered workload. ChatGPT
  capability read reports `available=true`, `provider_configured=true`,
  `human_authorization_store_ready=true`, and `admission_enabled=true`; provider
  readiness remains deferred until a plan-authorized submission. The runtime
  ceiling is 30 seconds, one in-flight run, estimated Sandbox cost $0.0013,
  and maximum Sandbox cost $0.01. Control-function charges are separate.
- Sites runtime values now advertise fingerprint
  `53b5d84a82830a360f1b90bab6087e54723d9db21989ff3fb5440400f3991eec` and
  registered digest
  `sha256:f0e1bbd44e0bd475dc2f19a548a96e041fc9cb48fc4160d4c0c4de02b0e00541`.
  The digest has not been reconciled with the locally rebuilt image or an
  authenticated Modal response. No current inference is accepted.
- Modal browser state shows the `gpu-control-sites` app with one inactive CPU
  control function, zero live function calls, and zero live Sandboxes. The app
  Details view exposes its resource configuration but not a trusted current
  OCI digest. Authentication/readiness and digest parity are still unverified.
- The current ChatGPT connector metadata still exposes the previous empty
  input schema for the separate provider-health diagnostic. Normal preparation
  and exact-plan submission remain the primary path; connector schema refresh
  for the optional diagnostic is unverified.
- The latest recorded Modal workload attempts failed with exit code 2 and
  cleanup confirmed, but predate the current Modal deployment. No inference
  has been run since that deployment.
- Modal Usage & Billing currently shows a $1 Workspace usage limit, $0.10 in
  credits used, $0 in charges, and an “Add payment method” action. This is a
  snapshot, not a durable no-charge guarantee. Modal documents the Workspace
  usage limit separately from the net spend limit and describes automatic
  monthly and incremental billing; see
  [Modal budgets](https://modal.com/docs/guide/budgets) and
  [Modal billing](https://modal.com/docs/guide/billing).
- Modal's API-token inventory is empty; the named main-environment Proxy Token
  remains available to the Site. No temporary Workspace API token is retained.
- PR #68 remains open and Draft. CI reruns on each push; preceding head
  `3e31de5` passed all six checks. The D1 migration test includes migration
  0008.
- Security diff review of this change found no source-level candidate
  vulnerability. Coverage is partial: live Sites identity-header provenance,
  cross-account denial, provider image/readiness, payment limits, and the
  connector's health schema remain unverified. Report:
  `~/.codex/state/plugins/codex-security/scans/gpu-control-pr58-current-candidate/d119bd791f26775b9887c79ec7315db7cda9f16a_20261113T121318Z_e9aj3n3p/report.md`.
- Next gates: obtain one-use owner confirmation for a fresh exact plan; verify
  the authenticated Modal preflight, inference artifact, provenance and
  cleanup; reconcile the deployed image digest; then complete independent
  cross-account denial and P0 security review. The live Modal UI showed the $1
  Workspace usage limit, $0.10 credit usage, $0 charges, and a prompt to add a
  payment method to raise the limit. Preserve that limit and the $0.01 Sandbox
  ceiling. RunPod GPU and paid training remain parked.
- Evidence: [Sites Version 32 and environment 34 acceptance](acceptance/2026-11-13-sites-v32-admission-enabled.md).

## ChatGPT Sites and Modal fingerprint refresh — 2026-11-13

- Reconciled the live Sites fingerprint environment key to the fixed Modal
  workload fingerprint and redeployed existing Site Version 31. Sites
  environment revision 33 is active; MCP remains enabled and admission remains
  `false`.
- ChatGPT capabilities now return the matching fingerprint, but still report
  `provider_ready=null`, `CPU_WORKLOAD_ADMISSION_DISABLED`, and
  `paid_execution=parked`. No provider health request or new Sandbox was
  started during this refresh.
- The two newest owned Modal Sandbox runs remain failed with
  `MODAL_WORKLOAD_EXIT_2`; cleanup is confirmed and neither produced an
  artifact. They predate the current fingerprint refresh and do not validate
  the refreshed path. Modal currently shows zero concurrent Sandboxes.
- Current Modal Usage Limit snapshot: `$1` Workspace usage limit, `$0.10`
  credit usage, `$0` charges. Recheck before any run. See
  [`ChatGPT Sites and Modal fingerprint refresh`](acceptance/2026-11-13-chatgpt-sites-modal-fingerprint-refresh.md).

## Authenticated Modal health diagnostic and Site publish — 2026-11-13

- Added the owner-allowlisted `experiment_provider_health` MCP operation. It
  makes an authenticated GET to Modal `/v1/health`, compares readiness, source,
  workload, digest, fingerprint and runtime limit, and explicitly reports that
  no Sandbox or inference was started. Its description discloses separately
  billed control-function requests; the MCP annotation does not mislabel this
  billable/stateful diagnostic as read-only or idempotent.
- A D1 atomic workspace-wide cooldown permits at most one health request per
  60 seconds. Migration `0007_modal_health_check_limit.sql` adds one shared
  limiter row without storing user IDs. D1 migration replay passed, Site Worker
  tests passed **32/32**, and Site build plus packaged-artifact validation
  succeeded. `git diff --check` passed.
- The candidate is on GitHub PR #68 and deployed as Sites Version 30 from
  Site-source commit `b97c5ceaad1d509c262d66a07015f74bb4e17546`; Version 31
  then republished the corrected source README from
  `7be42adca5306a7cd3d7ecd84718af47969dd9b0`. Both deploys succeeded with MCP
  enabled and environment revision 32; Version 31 has the same packaged
  Worker archive hash as Version 30. Live D1 now lists
  `modal_health_check_limits`; live admission remains false and the previously
  registered digest/fingerprint remain unchanged.
- The existing ChatGPT GPU Control connector still exposes its prior tool
  schema in this session, so the new diagnostic has not yet been invoked through
  ChatGPT. An anonymous public `tools/list` request received HTTP 401; no
  authentication was fabricated. No Modal health call or Sandbox was started
  from this change.
- Full deployment evidence and the exact remaining acceptance are recorded in
  [`Sites Version 30 acceptance`](acceptance/2026-11-13-sites-v30-modal-health-diagnostic.md).
- A follow-up failure-path regression now also proves a D1 limiter-write error
  prevents any Modal request. The worker suite is **33/33** after this addition;
  this changes tests only and does not alter the deployed Worker archive.

## Modal candidate deployment update — 2026-11-13

- PR #68 head `496e28cdb1b257c2a508e56a11fcdb07f6aa8028` is deployed to
  Modal `unjuno/main`. The first attempt exposed an image build-order error
  (`add_local_dir` after a non-copy local source); the fix copies the bootstrap
  into the API image. Full Python verification passed **573 tests, 1 skipped**;
  `git diff --check` passed. All six exact-head GitHub checks pass.
- Modal created API image IDs `im-4K01UJNs0MRcjkglisct1w` and
  `im-Z63nygRSH8lcUALSM2Pfrn`. This is deployment evidence only: unauthenticated
  `/v1/health` returned HTTP 401, and authenticated health/readiness and
  inference have not been verified. The imported source fingerprint is
  `53b5d84a82830a360f1b90bab6087e54723d9db21989ff3fb5440400f3991eec`;
  Sites still advertises `3bf90f4c3f99ab1bd9ad8f8a7714fbe63f4ccf8f308c729590e86f29c375d577`
  and digest `sha256:f0e1bbd44e0bd475dc2f19a548a96e041fc9cb48fc4160d4c0c4de02b0e00541`.
  No trusted rebuilt OCI digest has been registered, so admission remains
  disabled and no Sandbox was started.
- Modal UI showed a `$1` Workspace cap, `$0.10` cycle usage, `$0` charges,
  `$1 of $30/mo` free credits, and zero live containers/Sandboxes. The temporary
  Workspace token was revoked; token inventory showed zero API tokens and its
  temporary config was deleted. During the first UI issuance, the token value
  appeared in tool output; it was not used and was immediately revoked. The
  subsequent CLI config had mode `0644`, but its token was also revoked and the
  config removed. No credential is retained.
- Details: [`Modal deployment and credential cleanup`](acceptance/2026-11-13-modal-main-deploy.md).

## Sites production reconciliation — 2026-11-13

- Sites Version 29 is now deployed from the GitHub candidate's synchronized
  source. The Site-only source commit is
  `6144d58acf6de609c8ac42d0b06542e29d89b1ab`; production environment revision
  remains 32. The publish applied D1 migrations 0005–0006; the live schema
  overview now includes `authorization_challenges`, `human_authorizations`,
  `provider_account_leases`, and `provider_account_lease_events`.
- Fresh ChatGPT capabilities confirm the exact-plan authorization flow is
  present and the owner authorization store is ready. Admission remains
  `false`; capabilities report unavailable with
  `CPU_WORKLOAD_ADMISSION_DISABLED`. Worker error logs were empty in the
  five-minute post-deploy window. No inference or D1 row read/write was made.
- The synchronized archive SHA-256 is
  `e1a7a2666e895df1133a7ef1690e8ac1a54fff9ec67cc81c8fd8a0ad21b0092a`.
  Site-source `npm test` passed 30/30, and build and validation succeeded.
  Modal showed zero live Sandboxes and zero running control calls; no provider
  compute was started. See
  [`Sites Version 29 production acceptance`](acceptance/2026-11-13-sites-v29-production-deploy.md).
- PR #68 remains Draft at GitHub head `496e28cdb1b257c2a508e56a11fcdb07f6aa8028`;
  all six exact-head checks pass. The Site-only deploy commit is separate from
  GitHub history. Modal's rebuilt
  OCI image digest and fingerprint still do not match the current candidate,
  and the independent-account browser check, independent PR review, repository
  P0 audit, Modal image readiness, and post-deploy authorized inference remain
  open. Keep admission closed.
- Recomputed the Modal candidate fingerprint by importing the checked-out
  `app.py` under its pinned Modal/FastAPI dependencies: current source yields
  `53b5d84a82830a360f1b90bab6087e54723d9db21989ff3fb5440400f3991eec`.
  Earlier current-state notes listed `0fc60d18…`; that value is stale for
  this exact checkout. Live Sites still advertises `3bf90f4c…`.

## Build backend dependency pin — 2026-11-13

- PEP 517 requirements now pin setuptools and wheel, and `build-constraints.txt`
  pins and hashes their build dependencies. CI verifies the build before
  syncing the locked environment. Local verification on uv 0.11.17 passed:
  `uv lock --offline`, hash-checked `uv build`, locked offline sync, and the
  complete Python suite (**573 passed, 1 skipped**). At code commit `cc076b8`,
  all six exact-head CI checks passed using the repository-pinned uv 0.10.0;
  the exact-range Codex Security diff scan reported zero findings. This is not
  the repository-wide P0 audit.
- See [`build backend lock acceptance`](acceptance/2026-11-13-build-backend-lock.md).

## Current goal recheck — 2026-11-13 05:46 UTC

- PR #68 remains open as Draft, with no independent GitHub review. Current
  source update is the migration replay test; subsequent commits only update
  documentation. The latest full six-job CI run passed Python 3.11, 3.12,
  3.13, Sites Worker/D1 contract, Project bridge tests, and trusted reference
  container. No independent review is recorded.
- A fresh Semgrep 1.161.0 `p/security-audit` scan reported one warning at
  `project_control/runner.py:147`, the documented SHA-1 use for Git blob object
  ID compatibility with `usedforsecurity=False`.
- A fresh redacted, worktree-only Gitleaks scan found five
  `generic-api-key` matches: four `TOKENIZER_SHA256` checksum occurrences in
  source/generated code and one test-only completion-key fixture. No live
  credential was verified. This scan did not cover Git history; the earlier
  full-history scan's 11 reviewed matches is recorded above.
- The Sites source reconciliation and read-only D1 overview found production
  Version 28 source drift and missing human-authorization tables. The live
  submit route remains unsafe to call; production environment revision 32
  explicitly keeps admission `false`. Modal secret values were not returned by
  the environment reader. See
  [`2026-11-13 Sites source reconciliation`](acceptance/2026-11-13-sites-source-reconciliation.md).
- Static scans of the separately fetched deployed Version 28 source completed:
  Semgrep `p/security-audit` reported 0 findings; redacted Gitleaks reported
  three `TOKENIZER_SHA256` 64-character hex checksums and no verified provider
  credential. These scans cover the deployed source snapshot only and do not
  close the P0 audit.
- Added a SQLite replay regression covering migrations 0000–0005 and synthetic
  existing D1 rows; `uv run --locked pytest` passes 573 tests with 1 skipped.
  This proves migration compatibility on local SQLite, not on live D1.
- Sites applies hosted D1 migrations before Worker upload; failed deployments
  may leave the schema advanced. Migration 0005 is additive, and the runbook
  now requires deployment/schema reconciliation before retry instead of manual
  reapplication or rollback.
- Repository-wide Codex Deep Scan and independent review remain incomplete.
  Local scans and green CI are not substitutes for either.

## Dependency audit and remediation — 2026-11-12 17:31 UTC

- PR #68 is open as Draft. The dependency fix at code head
  `7b16186cd35c621a33f550efded78aabe63a64d4` passed all six required
  exact-head checks, including the new audit step in Python 3.12. No independent
  review is recorded.
- Fresh ChatGPT capabilities still report Modal health ready but
  `admission_enabled=false`, `available=false`, and
  `CPU_WORKLOAD_ADMISSION_DISABLED`. Run `e9330c5bb5454f42bb3dabe058091dc0`
  remains failed with confirmed cleanup and no artifact. Earlier successful
  records predate retirement of the local Runner and do not establish current
  Modal success.
- The signed-in Modal UI shows a `$1` Workspace limit, `$0.07` credits used,
  `$0` charges, and zero deploy API tokens. No app deployment, setting change,
  or provider run occurred in this refresh.
- Dependency audit found 10 advisory records (five distinct advisories) for
  Starlette in the previous Modal API image dependency resolution
  (`fastapi==0.128.2` selected `starlette==0.50.0`). The candidate API image
  now installs a hash-locked dependency
  set from `sites/gpu-control-sites/modal/requirements.txt`, generated from
  `requirements.in` with FastAPI `0.162.2` and Starlette `1.10.0`. A fresh
  pip-audit scan of 42 development and Modal API packages found no known
  vulnerabilities. CI now audits both locked dependency sets in the required
  Python 3.12 job. The findings correspond to Starlette's [advisory list](https://github.com/Kludex/starlette/security/advisories);
  the fixes are documented in its [release notes](https://github.com/Kludex/starlette/blob/main/docs/release-notes.md).
  This candidate change has not been deployed.
- The whole-repository Codex Deep Scan remains incomplete because the current
  host still lacks its required managed read-only filesystem profile. Do not
  treat dependency scanning or local Semgrep/Gitleaks checks as a replacement.

## Local security-tool refresh — 2026-11-13

- PR #68 already exists as a Draft and currently points at this checkout's
  exact head `9cdb8eb88e6eca9c8384045ce87ea269a65ba848`; creating another Draft
  would duplicate the same candidate. The GitHub API confirms the PR is open,
  based on `codex/gpu-control-p1-dcr-v9-review`, and its six required exact-head
  checks are green.
- A local Gitleaks scan across the full Git history reported 11
  `generic-api-key` matches. All 11 were inspected without treating their
  strings as credentials: they map to pinned SHA-256 checksums, test-only
  fixtures/idempotency values, or synthetic encoded test data. No live
  credential was verified. This is a reviewed false-positive set, not proof
  that all secret exposure risks are absent.
- A local Semgrep `p/security-audit` scan parsed about 100% of 254 tracked
  files (50 excluded by `.semgrepignore`) and produced one warning for SHA-1
  in `project_control/runner.py`. That code reproduces GitHub Contents API's
  Git blob object ID solely for source-integrity matching; it is not used for
  signatures, credentials, or security tokens. The official API example links
  `sha` to the Git blob endpoint. The code now sets `usedforsecurity=False` and
  documents the purpose. Semgrep still reports the rule because it does not
  account for that flag; the warning remains visible and reviewed rather than
  suppressed. All 19 Project Control unit tests pass.
- GitHub Code Scanning has no analysis recorded, and Dependabot alerts are
  disabled. The Codex Security repository-wide P0 scan remains unstarted
  because the active session lacks its required managed read-only filesystem
  profile. These local checks do not replace that audit or an independent PR
  review.

## Live refresh — 2026-11-13 17:05 UTC

- PR #68 is open as Draft at head
  `e816eae970f9fe04443c1e56708a4f3a3a8ae9d5`, stacked on
  `codex/gpu-control-p1-dcr-v9-review`. All six required exact-head GitHub
  checks passed. It still has no independent approval and remains Draft.
- Current PR changes include historical execution-origin labels, bounded Modal
  exit-2 preflight diagnostics, a D1 cancellation/finalization guard, and
  regression coverage for the real workload's missing-identity guard.
  Local verification passed: Sites Worker 25/25, Modal bootstrap 5/5, build,
  Site artifact validation, and `git diff --check`.
- The focused Codex Security diff scan
  `ce9035fb-329e-4b5d-a51b-d5a00c895286` reviewed the Worker, its tests, and
  the acceptance record; it reported zero findings. It is not the P0
  repository-wide audit and does not cover the latest PR changes. A new diff
  scan attempt did not start and returned no scan ID.
- The `gpu-control-sites` Site remains public at Version 28, source commit
  `237c0bed24277cf7c808f8c0e9946c71d517288c`, environment revision 32. The
  current PR patch has not been deployed to Sites, and live `experiment_list`
  responses still omit `execution_origin`. Production remains on the prior
  response contract.
- A fresh ChatGPT capability read reports Modal provider health ready, but
  `admission_enabled=false`, `available=false`, and
  `CPU_WORKLOAD_ADMISSION_DISABLED`. Recent live run history still includes
  five Modal failures and older successes attributed to the retired local
  Runner. The latest run `e9330c5bb5454f42bb3dabe058091dc0` remains failed
  with `MODAL_WORKLOAD_EXIT_2`, cleanup confirmed, and no artifact. The live
  fingerprint is `3bf90f4c3f99ab1bd9ad8f8a7714fbe63f4ccf8f308c729590e86f29c375d577`;
  the current PR Modal candidate computes
  `0fc60d1890c26a646330a0d848750a0dedc03ff8a56a6e6dd214dba1e3471560`.
  The candidate is not deployed; no deployment, D1 write, or provider run was
  performed in this refresh.
- The Sites runtime environment inventory has no `RUNNER_BEARER_TOKEN` or
  `RUNNER_SERVICE_TOKEN` key; Sites masks secret values, so this records key
  names only. The current checkout has no tracked macOS Keychain launcher or
  LaunchAgent manager, and the host has no matching GPU Control launchd job or
  Runner process. Historical D1 `runner_heartbeats` and run records are kept as
  data evidence. `project_control/runner.py` is a separate GitHub Project
  bridge component, not the retired personal-host compute Runner.
- The P0 Deep Security Scan remains unstarted because this active session does
  not provide the required managed read-only filesystem profile. Cross-account
  Sites identity isolation, D1/R2 restore and retention, and current Modal
  execution acceptance remain open. RunPod/GPU and paid execution remain
  parked under `policies/repository-state.yaml`.

## Main branch protection refresh — 2026-11-12 15:56 UTC

- GitHub owner settings show a classic protection rule for `main`. It requires
  pull requests, one approval, dismissal of stale approvals, and approval of
  the latest reviewable push by someone other than its pusher. It requires
  these six checks: `Python 3.11`, `Python 3.12`, `Python 3.13`,
  `Trusted reference container`, `Project bridge tests`, and
  `Sites Worker and D1 contract`.
- The rule also requires the branch to be up to date, all review conversations
  to be resolved, and linear history; it applies to administrators and
  prohibits force pushes and branch deletion. The rulesets API returned an
  empty list, so the protection is the classic branch rule visible in the owner
  UI. The API's 403 did not establish that protection was absent.
- PR #68 is stacked on `codex/gpu-control-p1-dcr-v9-review`, not directly on
  `main`; the main rule describes the eventual merge gate. PR #68 remains Draft
  and has no independent review submissions, so it does not yet satisfy the
  one-approval rule.

## CI compatibility refresh — 2026-11-12 15:52 UTC

- PR #68 code branch head `2ca43d18d364213d4aa74b996d746bd643b7966a`
  upgrades the pinned `actions/setup-node` from v6.0.0 to official immutable
  v7.1.0 commit `949feb2413d6458794dcd2491c4babbbce0c15c1`, addressing the
  GitHub Actions Node 20 deprecation warning.
- Exact-head CI and Project bridge tests both passed on `2ca43d1`; all six
  reported checks succeeded and the prior Node runtime warning was absent.

## Current checkout and live capability refresh — 2026-11-12 15:48 UTC

- At the 15:48 UTC observation, PR #68 was at head
  `ac8efc265021e4dfe6d9169ef0c4a3b7e417229a` on `codex/sites-modal-runner`,
  matching `origin`; that commit updates only operations documentation. The
  latest code commit is
  `504e492ec2e03f79a94cfad41729d6e30531f598`, which adds
  `gpu_control_modal_bootstrap` to the Modal API image after the earlier
  `67f60a2` bounded Sandbox exit-marker change. PR #68 remains open as a Draft
  against `codex/gpu-control-p1-dcr-v9-review`.
- The code commit's exact-head GitHub runs passed: CI `43249691251` and Project
  bridge tests `43249691590`. No checks were created for the documentation-only
  head `ac8efc2`. A Security Review of the one-line image-packaging change found
  no issue; this is not an independent review of the full PR. No full-PR review
  is recorded.
- The ChatGPT Sites capability tool reports Modal provider health ready,
  admission disabled, and availability false with
  `CPU_WORKLOAD_ADMISSION_DISABLED`. Live Sites still expects fingerprint
  `3bf90f4c3f99ab1bd9ad8f8a7714fbe63f4ccf8f308c729590e86f29c375d577`; the
  current Modal candidate computes
  `0fc60d1890c26a646330a0d848750a0dedc03ff8a56a6e6dd214dba1e3471560`.
  The candidate has not been deployed and the Sites environment has not been
  updated to the candidate fingerprint.
- Latest run `e9330c5bb5454f42bb3dabe058091dc0` is still failed with
  `MODAL_WORKLOAD_EXIT_2`, cleanup confirmed, and no result or artifact.
  Modal's app overview shows 0 live containers and 0 live Sandboxes (5 Sandbox
  creations in the last 24 hours); no Sandbox was started during this refresh.
- Modal Usage & billing shows `$0.07` in credits, `$0` in charges, and a `$1`
  Workspace usage limit. The API-token page shows 0 tokens. The earlier `$0.05`
  snapshot is superseded; no token was created in this refresh.
- The repository-wide P0 Deep Security Scan did not start: the scanner requires
  a managed read-only filesystem permission profile, which was unavailable in
  the current session. Do not treat the one-line diff review as the P0 audit.
- Deployment and another Sandbox run remain unperformed. Modal admission is
  still closed; RunPod/GPU execution remains parked.

## Live branch refresh — 2026-11-13

- PR #68 remains open as a Draft, based on `codex/gpu-control-p1-dcr-v9-review`;
  head `67f60a2b39fd08840173e07fe6a049a1b3a66bec` adds a fixed Modal bootstrap
  marker for `SystemExit(2)`. Its PR-triggered CI (`43246512972`) passed the
  Python 3.11–3.13 matrix, trusted reference container, and Sites Worker/D1
  contract jobs; Project bridge tests (`43246512950`) also passed. No PR reviews
  are recorded yet.
- A Codex Security diff review of the four tracked code changes reported no
  findings. The new Python bootstrap test was manually inspected but was
  untracked and omitted from that scan's inventory. This is not the repository-
  wide P0 audit; that audit still requires a managed read-only filesystem
  profile, which this active session does not provide.
- Current ChatGPT capabilities remain `provider_ready=true`,
  `admission_enabled=false`, and `available=false`. Live Site registration
  advertises Modal fingerprint `3bf90f4c3f99ab1bd9ad8f8a7714fbe63f4ccf8f308c729590e86f29c375d577`;
  PR #68's bootstrap source computes `0fc60d1890c26a646330a0d848750a0dedc03ff8a56a6e6dd214dba1e3471560`.
  The Modal deployment and Site environment have not been updated to the new
  fingerprint, and no new Sandbox was started.
- Latest run `e9330c5bb5454f42bb3dabe058091dc0` remains failed with
  `MODAL_WORKLOAD_EXIT_2`, confirmed cleanup, and no result artifact. The new
  bootstrap marker has not yet been deployed or validated end to end.
- Modal's current Workspace cap is `$1`, with `$0.05` credits used and `$0`
  charges; API token inventory is empty. These facts do not authorize a run.
- The current checkout contains no tracked Keychain Runner implementation or
  active Sites Worker route for RunPod. A local process query found no matching
  Runner process. RunPod/GPU and paid execution remain parked.
- The GitHub integration returned 403 for branch-protection details and the
  rulesets API returned an empty list in that API read. A later owner-UI read
  confirmed the classic `main` protection rule documented above.

The full delivery objective remains open: complete the repository-wide P0
audit, obtain independent PR review, deploy and verify the fixed Modal
diagnostic, secure the exact-plan CPU run, complete recovery and cross-account
acceptance, then separately implement and validate the RunPod GPU path.

## Hosted Sites and provider status — refreshed 2026-11-12

Latest verified capability — 2026-11-12 13:46 UTC: the public ChatGPT Sites MCP Worker is
deployed as Version 28 from Site source commit
`237c0bed24277cf7c808f8c0e9946c71d517288c`, with production environment
revision 32 and D1/R2. The live ChatGPT capability read reported
`provider_ready=true`, all provider identity/health checks true,
`admission_enabled=false`, and `available=false` for `modal_cpu`. Paid
execution remains parked. The owner's ChatGPT connection has called the Site;
cross-account plugin access remains unverified.

The refreshed ChatGPT tool signature accepts
`experiment_prepare.max_cost_usd=0.01`, matching the usage-billed Sandbox
ceiling. The 15-second bounded Modal request timeout is deployed. The one
authorized one-token run `e9330c5bb5454f42bb3dabe058091dc0` failed with
`MODAL_WORKLOAD_EXIT_2` after 247 ms; Modal Sandbox
`sb-01M77ZZRFC1090CXA2W3MHDH7V` had no logs. Sites confirmed cleanup, but no
result or artifact was produced and the expected preflight line marker was
absent. Environment revision 32 has admission false; capabilities are ready but
unavailable. Another attempt needs a new exact-run authorization after a useful
diagnostic change.

An earlier 16-token ChatGPT-initiated Modal Sandbox run
`b3380814d0854d93a5d978799d670013` failed with exit code 2; cleanup was
confirmed and no artifact was produced. A fresh read-only history check also
found an earlier failed run `0f2a3ddaa7da40648600bae21ccd9ed1` at 11:25 UTC
with the same exit code and confirmed cleanup; its deployment/authorization
provenance is unknown. Modal Usage last showed a `$1` Workspace limit,
`$0.04` credits used, and `$0` charges at 12:35 UTC. The bounded preflight
diagnostic from `d1dd4fe` was deployed to Modal `unjuno/main` at 12:49 UTC;
the CLI returned success and the dashboard showed the app deployed just now
with zero live containers and zero live Sandboxes. The later authorized
diagnostic attempt and current admission state are recorded in the current
operational snapshot above. The one-hour Workspace deploy token was deleted
immediately after deployment; reloading the API-token page showed zero tokens.

The Modal dashboard's deployment timeline showed v4 at 2026-11-12 18:06 JST,
but its history row did not identify a source commit. The successful ChatGPT
run `eacc26ff2ad54cf69a1ee7665325b197` generated four tokens in 142 ms and its
complete R2 artifact was verified, but the run was performed by the local
Runner under Sites Version 16; it is not Modal evidence. Two Modal runs
(`96d7efef9542463d9fc51f47ffbfd5d7` and
`599473dcc1ed4034a42d849bcb42e261`) failed with cleanup confirmed before v4.
No successful inference after v4 is recorded. Site Version 24 now stores a
bounded Modal exit-code failure code without provider stderr, but no live run
has tested that diagnostic. A fresh ChatGPT capability read reports provider
health ready, admission disabled, and unavailable. Modal's account page
previously showed `$0.01` usage this cycle. The earlier temporary deploy token
was deleted; Modal's API-token page showed zero tokens after each revocation.
The Sites Worker has no
RunPod route; live RunPod and paid GPU execution remain parked.

The personal-host CPU Runner and its Keychain authentication path are retired.
Do not restore them. Older TinyStories successes remain historical evidence;
they do not establish current Modal execution success.

Before retirement, a ChatGPT-originated TinyStories 15M inference completed on
Sites Version 15 after a Runner process-loss recovery test.
Run `aa45b7d899de4c9aaff2ee73fa985cc6` used the registered workload source commit
`3cc7a765cbcbeb7abdfa0d607e8a44e4cdff2288` and image
`sha256:f0e1bbd44e0bd475dc2f19a548a96e041fc9cb48fc4160d4c0c4de02b0e00541`.
With prompt `A little bird found a bright blue feather.`, seed `719243`, and an
8-token limit, it generated 8 tokens in 291 ms, passed identity/sandbox checks,
returned `gpu_used=false`, and confirmed cleanup at `$0.00`. Its complete
999-byte R2 artifact was retrieved through ChatGPT; its locally computed
SHA-256 matches D1 metadata. A separate active-run process-loss probe expired
after 180 seconds and recovered as `runner_lost_recovered` with cleanup
confirmed, no retry, and no leftover container. A follow-up inference proved
the free CPU slot was available again.

This does not establish general model quality, repeated crash-window coverage,
cross-owner isolation, or GPU capability. The local Runner result is historical;
the two Modal failures predate v4, and there is no accepted post-v4 inference.
Modal recovery and real RunPod GPU acceptance remain open. Full evidence and gates are tracked in
[`decisions/2026-11-11-sites-d1-architecture-pivot.md`](decisions/2026-11-11-sites-d1-architecture-pivot.md).
The current staged plan is [`SITES_MODAL_RUNPOD_DELIVERY.md`](SITES_MODAL_RUNPOD_DELIVERY.md).
Run evidence: [`Modal and CPU inference chronology`](acceptance/2026-11-12-modal-and-cpu-inference-chronology.md).

The rest of this document records standalone CLI and provider-adapter status on
`main`; it does not supersede the hosted Sites acceptance snapshot above.

This document describes what `gpu-control` on `main` can do today. It deliberately distinguishes implemented offline/control-plane contracts from live paid GPU execution.

## Readiness summary

| Capability | Status | Notes |
| --- | --- | --- |
| Installable standalone CLI | Ready | Python 3.11+, locked dependencies, offline self-test. |
| Request/resource-policy validation | Ready | `gpu-control validate`; no network or GPU required. |
| Public GitHub source verification | Ready | `gpu-control verify-source`; verifies public repository, exact 40-character SHA, and Dockerfile path. |
| Synthetic provider contract self-test | Ready | `gpu-control provider-self-test`; no network or billing. |
| Trusted repository-owned container isolation fixture | Ready | CI exercises a bounded, secret-free reference container. |
| Generic external workload container execution | Not enabled | External Dockerfiles are not generally executed by this repository yet. |
| Decision/context security policy | Ready at policy/CI level | Action constitution, source-to-sink trust policy, failure catalog, and adversarial fixtures are present. |
| Approved execution plan contracts | Ready offline | Immutable/fingerprinted plans, pricing evidence, durable lifecycle state, cleanup state, and bounded result manifests are implemented. |
| Structured exact human authorization | Ready for RunPod adapter boundary | Runtime validator and expiring `LiveExecutionPermit` exist; RunPod adapter construction/submission requires the exact unexpired permit. End-to-end paid workflow wiring remains absent. |
| Current RunPod REST v2 transport layer | Ready offline | Fixed `api.runpod.io/v2` client, cursor-paginated List Pods with bounded complete inventory, v2 create/get/delete, trusted Network Volume attachment, and response identity checks are mock-tested. |
| Current RunPod pricing/availability evidence | Ready offline | Fixed REST v2 GPU catalog, secure price/capacity, VRAM, exact Network Volume datacenter, HIGH stock, 300-second maximum TTL, and content-digest binding are mock-tested. |
| RunPod REST v2 provider adapter | Ready offline for selected canary | Canonical v2 adapter requires current pricing evidence, exact Network Volume DC, unexpired live permit, and v2-backed occupancy/reconciliation before create. |
| RunPod ambiguous create/cleanup reconciliation | Ready offline on REST v2 transport | Bounded occupancy/reconciliation consumes every cursor page and remains fail-closed. Provider behavior and cleanup remain unverified live. REST v1 is retained for offline compatibility only and is forbidden for live calls. |
| Authenticated Orbitune completion v3 | Ready offline | Root signer binds exact result bytes and the observed process exit code into HMAC-SHA256 evidence; legacy v2 remains only during migration. |
| RunPod Network Volume/S3 result transport | Ready offline | Fixed RunPod S3 origin, trusted `/outputs` mount, exact two-object bounded collection, and v3 authentication are mock-tested. Live verification and real credentials/volume are pending. |
| Orbitune paid-canary result acceptance | Ready offline | Workload-specific acceptance accepts authenticated log-v2 or durable volume-v3 evidence and remains separate from provider cleanup/finalization. |
| Pre-cleanup result capture/finalization | Ready offline | Provider-neutral ephemeral-result capture is durable and bounded. |
| Production Pod-log SSE | Officially documented, not live verified | Current RunPod REST v2 documentation exposes `GET /pods/{id}/logs` as SSE. It is not used as the result path because its account behavior and terminal semantics have not been live verified. |
| Paid GitHub Actions workflow | Not present yet | `main` contains CI and dry-run workflows only. It must not be added/enabled until external GitHub gates and initial live provider verification are complete. |
| Live paid GPU execution | Disabled | Repository state is `parked`; paid/provider/result live flags remain off. |

## Current selected canary

The repository currently records this canary workload:

- repository: `Unjuno/orbitune`
- source SHA: `fc131174a9b529a9825f54fccf1a7df4c63c9a1a`
- Dockerfile: `workloads/runpod-training-canary/Dockerfile`
- workload id: `orbitune-runpod-training-canary-v1`
- GPU profile: `cheap-24gb`
- maximum runtime: 30 minutes
- maximum cost ceiling: USD 0.30
- completion protocol: `gpu-control-hmac-sha256-v3`
- exact-main full pytest run: `33313993621` — passed
- exact-main RunPod canary smoke run: `33313993623` — passed

The source CI, signer isolation, current REST v2 adapter contract, current v2 price/DC-stock contract, and central offline volume-transport tests have passed in earlier candidate runs. The selected image now separates a root-owned signer from training UID/GID 10001. The control plane supplies a per-run key only to that digest-pinned wrapper and requires authenticated volume result transport before submission. That does **not** mean the control plane is authorized to spend money today.

## Durable result transport

The Pod-log limitation has a candidate durable-transport implementation and an offline-connected completion path:

1. a pre-existing RunPod Network Volume is mounted at trusted path `/outputs` when the Pod is created;
2. the root wrapper captures the per-run key, removes it before launching the unprivileged training process, and writes `completion-v3.json` over the exact `result.json` bytes and effective process exit code;
3. the Pod may exit and be cleaned up without destroying the Network Volume;
4. the control plane can read bounded objects through RunPod's S3-compatible API;
5. the control plane verifies the v3 HMAC, source, image, plan, execution nonce, result digest and signed exit code before mapping an exited Pod to `SUCCEEDED` or `FAILED`;
6. this boundary protects against the unprivileged training process, while the RunPod host and account administrator remain outside the signer threat model.

The transport is implemented and mock-tested, but not yet live-verified. Network Volume creation/resizing is deliberately not automated because it is a persistent billable resource.

## Provider-control and pricing path

The selected RunPod path has offline/mock components from price selection through result collection, but end-to-end result acceptance is gated:

- current GPU price and VRAM come from the fixed-origin REST v2 GPU catalog;
- exact per-datacenter stock is checked for the Network Volume datacenter;
- current price/DC evidence is short-lived and content-digest bound;
- the approved plan carries the exact price/reference/time window;
- `RunPodV2CurrentAdapter` rechecks that evidence and the Network Volume DC immediately before submission;
- current REST v2 creates the Pod and cursor-paginated v2 List Pods backs account occupancy/reconciliation;
- durable Network Volume/S3 collection and the root-signer contract are connected offline, while live injection and collection remain disabled pending provider acceptance;
- cleanup remains explicit and reconciliation-backed.

No live provider call is enabled. Provider acceptance must still prove the exact image receives the challenge, the training UID cannot read it, the bounded result is collected, and cleanup is reconciled before activation.

## Why live paid execution is still disabled

`policies/repository-state.yaml` remains the source of truth. Important remaining activation requirements include:

- protected `gpu-control/main` with required CI checks;
- control-plane context integrity and prompt/context gates;
- an owner-only protected `paid-runpod` Environment;
- Environment-scoped `RUNPOD_API_KEY` plus separate RunPod S3 credentials;
- a pre-existing Network Volume in a supported S3 datacenter;
- immutable published canary-image identity;
- live read-only verification of current pricing, exact-datacenter stock, and account occupancy;
- live verification of ambiguous-create, result collection, and cleanup reconciliation;
- protected paid-workflow wiring that constructs the exact current `LiveExecutionPermit` from trusted runtime evidence.

The 2026-10-31 GitHub API audit confirms `main` is protected with the seven
required Actions checks, one approval including approval after the last push,
strict/up-to-date checks, conversation resolution, linear history, and admin
enforcement. This satisfies the branch-protection prerequisite only; P1 PR #52
still awaits its independent approval. The same audit found no Environment
protection rules or deployment-branch policy on `Production` or `Preview`, and
no dedicated `paid-runpod` Environment. Do not treat repository access, a
successful dry-run, or available budget as authorization to spend money.

## What "ready" means here

A feature marked **Ready** is usable from `main` for the stated offline/read-only purpose. It does not imply that a downstream live provider action is enabled.

**Offline/mock only** means executable code and tests exist but no real provider credential or billable action was used to verify it.

**Live disabled** means policy intentionally prevents provider calls even if local code could otherwise construct them.

## Source of truth

When documentation and machine state differ, prefer:

1. `policies/repository-state.yaml` for current activation state;
2. `policies/paid-execution-policy.yaml` for paid-path identity/security requirements;
3. `policies/runpod-v2-policy.yaml` for the current Pod-control and pricing contract;
4. `policies/runpod-rest-v1-policy.yaml` for legacy offline compatibility state;
5. tests and current `main` implementation for executable behavior.
