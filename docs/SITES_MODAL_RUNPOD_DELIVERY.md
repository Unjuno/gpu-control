# ChatGPT Sites / Modal / Runpod delivery plan

## Goal

Make the ChatGPT Site the single public product and control-plane entry point
for registered experiments, while requiring authenticated ChatGPT identity for
every data-bearing or execution tool. Keep D1 for lifecycle state and R2 for bounded
results. Use Modal first for a small, fixed, low-cost compute path; retain Runpod
as the GPU path behind the existing approval, price, workload, result, and
provider-managed timeout gates. Vercel, Neon/PostgreSQL, and the macOS Keychain Runner are not
part of the target runtime.

The Site is the ChatGPT-facing interface and policy boundary. It does not itself
provide model compute. Compute remains an explicitly configured provider.

## Current RunPod candidate — refreshed 2026-11-21

- RunPod uses a queue-based Serverless endpoint, not a long-lived Pod. Sites
  submits one asynchronous job with a 30-second execution timeout and a
  five-minute total TTL. RunPod owns worker termination even if Sites becomes
  unavailable; no chat-driven schedule or heartbeat is a cleanup dependency.
- Before preparing or submitting a plan, Sites reads the exact endpoint through
  RunPod REST v2 and requires the immutable image, queue type, one GPU, the
  configured GPU pool, `min=0`, `max=1`, a five-second idle timeout, no ports or volumes, and a timeout no
  greater than 30 seconds. The endpoint must expose the exact source revision
  and image digest expected by the fixed worker.
- The worker accepts only the registered canary schema and invokes only the
  fixed GPU probe. The result remains bound to the owner, plan fingerprint,
  nonce, source SHA, image digest, and ephemeral completion HMAC key.
- Cost approval uses the five-minute provider TTL plus the exact five-second
  idle timeout as the worst-case billable window, including cold start and
  automatic retries. The usual 30-second handler limit is not presented as the
  worst-case charge.
- Offline Worker tests and the full Python suite pass for this candidate. This
  is not live GPU acceptance: the new immutable image, endpoint creation,
  admission activation, paid execution, and ChatGPT result retrieval remain
  gated by exact-head review and fresh authorization.

## Current Modal GPU candidate — refreshed 2026-11-21

- `modal-gpu-vector-add-v1` is integrated into the same ChatGPT
  prepare/submit/status/result/cancel surface through the authenticated Modal
  provider adapter. It invokes only the separately deployed
  `gpu-control-modal-gpu-canary/run_canary` function.
- The function fixes one T4, one embedded CUDA vector-add kernel, one GPU,
  blocked networking, no attached secrets, single-use containers, and a
  30-second provider timeout. Result validation binds the Modal call, run ID,
  plan fingerprint, source revision, workload, GPU evidence, and checksum.
- D1 keeps a Modal-GPU-specific `$0.01` per-run reservation and `$1` monthly
  project ceiling plus one active workspace lease. A maximum one-hour structured
  account record binds the observed Workspace limit, credit usage, charges,
  exact T4 price, source, and validity window into the approved plan and is
  rechecked at submit. `MODAL_GPU_WORKLOAD_ADMISSION_ENABLED` is an additional
  fail-closed environment gate; the Modal Workspace hard limit remains an
  independent outer stop. Cancellation remains pending until Modal reports the
  call cancelled; a local cancel request is never treated as cleanup evidence.
- Offline tests and forward-only migration replay pass. Live deployment remains
  blocked by Modal's payment-method requirement. No T4 call has been made, so
  this is implementation evidence, not real-GPU acceptance.

## Current live state — refreshed 2026-11-22

- ChatGPT Site Version 52 is active at the published URL with public
  audience and an owner-only MCP allowlist. The connected owner account can
  read capabilities and owner-scoped history. Current capabilities report
  Modal CPU, RunPod, Kaggle, Hugging Face and the Modal GPU adapter configured.
  RunPod paid admission and completion-transport verification remain disabled,
  and Modal GPU admission remains disabled, so configuration alone cannot start
  either paid GPU route. Kaggle and Hugging Face remain free-only with paid
  fallback forbidden.
- Version 52 pins the provider adapter to the exact deployed Modal hostname.
  The production environment revision is 45. RunPod's maximum catalog price is
  configured as `0.580000`, while the current price used for a plan must still
  come from RunPod REST v2 Catalog. A one-hour Modal GPU account record observed
  a $1 Workspace limit, $0.16 credits used, $0 charges, and the official T4
  list price; it does not open admission and expires automatically.
- The current Sites capabilities response registers fingerprint
  `8a786eb77ff845ed053ce939a4f4601705c01defb2b6fab7c1dd804ca04b09c5` and
  image digest
  `sha256:f0e1bbd44e0bd475dc2f19a548a96e041fc9cb48fc4160d4c0c4de02b0e00541`.
  These response values do not attest the running Modal image or its actual
  hard limits; provider health remains deferred until plan confirmation. The five recorded
  Modal-origin runs failed on November 12 before the November 13 Docker `CMD`
  correction was deployed. Source analysis points to the older image
  `ENTRYPOINT` bypassing the privilege-dropping bootstrap. A post-correction
  Version 38 Sandbox run has now verified the fixed path.
- Public Starter pricing does not reveal this Workspace's account balance,
  usage, or limits. Treat Modal as paid and usage-billed; credits may offset
  eligible usage. The `$0.01` Sandbox ceiling does not include control-function
  calls. For owner-selected tests, check each provider's available prepaid
  balance or included quota after pending commitments, including control and
  storage costs. Stop if coverage is unknown or a payment could be triggered.
  Preserve per-run and monthly limits. Never enable automatic top-up.
- The fixed Modal provider adapter is deployed to `unjuno/main`. Its current
  one-hour deployment token must be revoked or allowed to expire before final
  acceptance. Any additional Function call still requires a fresh exact
  ChatGPT confirmation and must preserve the deployed fingerprint, digest,
  hard resource limits, result and cleanup checks. RunPod is configured but
  remains fail-closed until the live completion transport is verified and paid
  admission is explicitly opened.

## Historical baseline — refreshed 2026-11-13

- The public Site `gpu-control-sites` is active at
  `https://gpu-control-sites.unjuno.chatgpt.site`, with deployed Version 28,
  Site source commit `237c0bed24277cf7c808f8c0e9946c71d517288c`, and current
  environment revision 32.
- Its current Sites access mode is `public` (access revision 2). A Site-hosted
  plugin exists and is connected for the owner; this does not
  establish that another user's ChatGPT process can install or call it.
- The latest live ChatGPT capabilities read passed all eight Modal health
  checks and reported `available=false` and `admission_enabled=false` for
  `modal_cpu`. The current tool schema accepts the `$0.01` Sandbox-only
  ceiling. No successful Modal inference after the dashboard v4 deployment is
  recorded. The one authorized diagnostic run
  `e9330c5bb5454f42bb3dabe058091dc0` failed with exit code 2 after 247 ms;
  cleanup was confirmed and no artifact was produced. Its expected preflight
  line marker was absent, so the cause is still unknown. Admission is closed at
  environment revision 32. Paid execution remains parked, and another Sandbox
  requires new exact-run authorization.
- D1 and R2 remain the Site's storage bindings. Preserve their current records,
  migrations, artifacts, and historical evidence during provider changes.
- The macOS LaunchAgent and its local runtime were removed, and the two local
  Keychain items used by that Runner were deleted. Do not re-provision or use
  that authentication path.
- Modal usage limit and RunPod balance must be freshly checked before the next
  live run; prior account observations are historical only. Credits are not a
  hard billing stop, and a balance is not authorization to spend.
- Vercel and Neon are retired from the target runtime. Their historical
  records remain historical evidence and must not become deployment gates.

## Live acceptance refresh — 2026-11-13

The connected ChatGPT plugin can list the authenticated owner's runs, and an
anonymous POST to `/mcp` receives HTTP 401. A real `experiment_prepare` call
also created an expiring plan, but the production tool response returned
`approval_required=false` and no confirmation URL. The current PR #68 Worker
source requires exact-plan approval, so the live Site does not yet provide the
required confirmation flow. The plan was not submitted; provider admission
remains closed. A fresh read-only source checkout confirms Version 28 is bound
to a separate Cloudflare artifact Git repository at commit `237c0bed…`; that
source lacks the exact-plan approval migration and currently triggers Modal
health before any authorization check. Its Worker suite passes 22 tests but
covers this older behavior. The complete comparison and verification limits
are recorded in
[`acceptance/2026-11-13-live-chatgpt-mcp-recheck.md`](acceptance/2026-11-13-live-chatgpt-mcp-recheck.md).
See also [`acceptance/2026-11-13-sites-source-reconciliation.md`](acceptance/2026-11-13-sites-source-reconciliation.md).

## Target boundaries

```text
ChatGPT
  -> public ChatGPT Site MCP Worker (authenticated owner-scoped operations)
       -> exact-plan, owner-authenticated Site confirmation before paid submit
       -> D1: owner-bound plans, executions, idempotency, lifecycle
       -> R2: bounded result artifacts
       -> Modal: fixed registered function, authenticated, async submit/collect
       -> Runpod Serverless: bounded queue job after activation requirements
```

- The Site accepts only a registered workload and bounded parameters; no user
  supplied shell command, Dockerfile, image, provider URL, secret, or owner ID.
- A Modal entry function authenticates the Site request, verifies a
  run-bound request signature, and dispatches only the fixed compute function.
  The compute function receives no provider credentials or signing key. It must
  use bounded inputs, a finite timeout, no retries that can duplicate a run,
  restricted Modal access, and blocked outbound networking where supported.
- Modal's async call ID is opaque provider state. Persist it only after strict
  validation and bind it to the D1 run, plan fingerprint, and workload identity.
  Reconcile ambiguous submission before any retry.
- Runpod remains disabled until its current Serverless API contract is verified from the
  authenticated OpenAPI/API surface, and all current live authorization,
  pricing, account occupancy, result transport, cleanup, and control-plane
  integrity gates pass. Do not infer live readiness from offline tests or the
  account balance.
- The requested distribution target is public access through ChatGPT. Public
  hosting alone is insufficient: the Site's generated plugin is a separate
  access-controlled object. OpenAI's current help guidance says personal/Pro
  accounts cannot directly share a Site-hosted plugin with other users; a
  Business/Enterprise workspace can share it within that workspace, while
  general public availability requires the supported public plugin review and
  publication route. Choose and verify the supported route before claiming
  another ChatGPT process can use it.
- The Site is publicly discoverable, but all tool calls that read or mutate
  user/run state require the Sites-injected authenticated user ID. Anonymous
  callers may discover the public shell and tool schema only; they cannot
  prepare, submit, poll, cancel, or read results. Every D1 query remains scoped
  to that verified ID. Never accept an owner ID from tool arguments.
- Public execution adds abuse and cost exposure even when callers are signed in.
  Enforce per-user and global concurrency/rate/cost bounds before enabling Modal;
  Runpod stays parked until separately approved. Provider credentials remain
  server-side and are never returned to a caller.
- Production deployments must use the existing Site ID and preserve D1/R2
  bindings and data. Confirm the native Sites access mode supports the intended
  public discovery plus per-call identity behavior before changing audience.

## Delivery sequence and acceptance

### 0. Repository and account inventory

- Reconcile this checkout, `main`, open PRs, current Site Version 28, D1/R2
  bindings, deployment state, Modal workspace limits, and Runpod active-resource
  state. Refresh the live snapshots before each deploy or provider operation.
- Resolve the ChatGPT distribution route for non-owner users and test with a
  genuinely separate ChatGPT identity; a public Site URL or the owner's plugin
  call is not sufficient evidence.
- Retain append-only historical acceptance records; mark superseded operating
  instructions rather than rewriting past observations as if they never
  occurred.
- Completion: a source-of-truth status page distinguishes live state, offline
  implementation, and historical evidence.

### 1. Retire the local Runner — source retirement complete

- The tracked compute Runner, Keychain launcher, LaunchAgent manager, and local
  polling process have been removed. The Worker keeps legacy `/runner/*` routes
  closed; the Sites environment inventory recorded no `RUNNER_BEARER_TOKEN` or
  `RUNNER_SERVICE_TOKEN` key names. The host has no matching managed process.
- Historical run, heartbeat, and artifact records remain preserved in D1/R2.
  `project_control/runner.py` is a separate GitHub Project bridge, not the
  retired compute Runner.
- Active runtime and setup paths no longer require Keychain or a macOS unlock.
  Historical documentation records are retained as history, not instructions
  to restore the old path.

### 2. Modal CPU vertical slice

- Package the existing pinned TinyStories workload as a minimal Modal app with
  separate authenticated dispatch and restricted compute functions.
- Implement D1-backed idempotent submit/status/result/cancel behavior and
  authenticated result validation before writing to R2. Keep current capability
  disabled until exact endpoint, proxy-token, signature, image/source identity,
  timeout, and cleanup behavior are verified.
- First live probe must be CPU-only, one invocation, a short runtime, and within
  the account's current cap. Record observed usage before considering another
  call.
- Before any provider health or submit call for a plan, show its exact inputs
  and cost caveats on the owner-authenticated Site confirmation page. Persist a
  short-lived, exact-fingerprint authorization and consume it atomically with
  run reservation. Reject missing, expired, replayed, cross-owner, and
  mismatched approvals. A browser confirmation event is not cryptographic proof
  of manual interaction; retain that limitation in the product and review.
- Completion: an actual ChatGPT conversation prepares, submits, observes,
  retrieves, and verifies a result through Sites → Modal → Sites/D1/R2, and the
  Modal invocation reaches a terminal state with no lingering compute. An
  exact-plan confirmation is required once; an anonymous request is rejected,
  and a second authenticated user cannot read,
  cancel, or retrieve the first user's run. The second user's own ChatGPT
  process must discover/install/connect the plugin and complete the same flow.

### 3. Recovery and operations

- Exercise duplicate submit, lost response after dispatch, stale call ID,
  timeout, provider failure, cancellation race, D1 write failure, R2 write
  failure, and restart between every persisted lifecycle transition.
- Add bounded reconciliation and idempotent cleanup. Preserve failed evidence
  without making it a successful result.
- Completion: each injected failure has deterministic terminal or explicitly
  recoverable state, no blind duplicate submission, no orphaned active compute,
  and a documented recovery procedure.

### 4. Runpod Serverless offline and live readiness

- Revalidate Runpod REST/OpenAPI, endpoint configuration, and pricing contracts from current
  official sources. Update the existing provider adapter and policies without
  enabling live calls.
- Complete workload provenance, immutable published image, exact endpoint/price,
  authenticated result transport, structured authorization, environment
  isolation, provider-enforced timeout, and scale-to-zero acceptance.
- Only after every activation prerequisite is met, conduct one owner-authorized
  bounded GPU canary with a fixed cost ceiling and immediate cleanup. No paid
  workflow or live flag is enabled as a shortcut.
- Completion: the real ChatGPT flow returns independently verifiable GPU
  evidence, actual cost and runtime, authenticated result, and confirmed
  cleanup; a repeat is separately authorized.

## Current blockers — refreshed 2026-11-15

1. The fixed Modal CPU vertical has one accepted owner-confirmed live run with
   a digest-verified R2 artifact and confirmed cleanup. The next Site source
   candidate changes `/submit` to return after deterministic Sandbox acceptance
   while `/status` owns capture and cleanup. It is committed and tested but is
   not yet published or live-repeated.
2. Recovery mocks cover parallel/duplicate reservation, a lost submit response,
   a status timeout, delayed not-found reconciliation, provider failure,
   cancellation/result races, and retry after D1 or R2 persistence failure.
   Live repeatability, cancellation, forced restart, lease-expiry/orphan
   reconciliation, and backup/restore drills remain unaccepted.
3. The full-repository P0 source scan completed with zero source-backed
   findings. Runtime identity, provider behavior, and account configuration
   remain separate acceptance gates.
4. RunPod and GPU execution remain parked. Current account occupancy, supported
   authenticated result transport, immutable GPU image, exact offer/price,
   execution, result verification, actual spend, and cleanup still require live
   evidence.
5. Public Site reachability must not become anonymous compute authorization.
   Owner-only execution remains required; a genuinely separate ChatGPT account
   denial/distribution test is still open.

## Historical blockers snapshot — before the accepted Modal CPU run

1. Sites Version 28 and the live Modal app remain on the old fingerprint
   `3bf90f4c3f99ab1bd9ad8f8a7714fbe63f4ccf8f308c729590e86f29c375d577`.
   PR #68's diagnostic candidate computes
   `0fc60d1890c26a646330a0d848750a0dedc03ff8a56a6e6dd214dba1e3471560`; the
   current exact-plan confirmation implementation is source-only and not
   deployed. Admission remains disabled. The latest Modal run failed with exit
   code 2 despite confirmed cleanup. Required next evidence is exact-head
   security review and CI, applying/verifying D1 migration 0005, publishing and
   refreshing the Site plugin, a ChatGPT owner confirmation flow, separate-user
   denial, a refreshed spend snapshot, and a newly authorized bounded canary.
2. The local Runner is retired. Mock coverage now includes duplicate submit,
   ambiguous response, timeout, cancellation/result race, and D1/R2 write
   failures. Live forced restart, lease-expiry reconciliation, cross-account
   access, D1/R2 restore, and retention/orphan cleanup remain unaccepted.
3. RunPod live use remains parked. The canonical API and pricing path now use
   REST v2, with current public OpenAPI and catalog contracts reviewed offline.
   Live account, result, cleanup, concurrency, security, and spend acceptance
   remains required.
4. Public Site hosting does not currently prove public plugin distribution. The
   account's eligible sharing/publication route and a separate-user ChatGPT test
   remain unresolved.
5. Repository-wide P0 review is still open. The focused timeout diff scan found
   no actionable issue, but the full Deep Scan could not start because the
   coordinator reported that the parent did not provide a managed filesystem
   permission profile. The installed `/opt/homebrew/bin/codex` is version
   `0.146.1` and exposes `--sandbox read-only`; do not bypass the missing managed
   profile by selecting a broader sandbox.

## Continuation refresh — 2026-11-13 17:05 UTC

- Current checkout is clean at PR #68 head
  `e816eae970f9fe04443c1e56708a4f3a3a8ae9d5`. All six required exact-head GitHub
  checks passed; PR #68 remains Draft without independent approval.
- The cancellation/result race guard is covered by a Worker regression test.
  The Modal bootstrap regression also executes the fixed inference file with
  missing identity and observes `PREFLIGHT_RETURN_LINE_43`, normalized to API
  exit code 2. Local Worker tests passed 25/25, bootstrap tests 5/5, build and
  artifact validation passed.
- The latest authenticated ChatGPT capabilities read reports all eight Modal
  health checks true, `admission_enabled=false`, and
  `CPU_WORKLOAD_ADMISSION_DISABLED`. The latest run
  `e9330c5bb5454f42bb3dabe058091dc0` remains failed with cleanup confirmed and
  no artifact. No production deploy, D1 write, or provider run occurred in this
  refresh.
- Live Site registration still expects fingerprint
  `3bf90f4c3f99ab1bd9ad8f8a7714fbe63f4ccf8f308c729590e86f29c375d577`; the
  current PR candidate computes
  `0fc60d1890c26a646330a0d848750a0dedc03ff8a56a6e6dd214dba1e3471560`.
  The diagnostic is not deployed and current inference is not accepted.
- The source tree no longer contains the macOS Keychain compute Runner. The
  whole-repository P0 audit, independent review, cross-account Site test,
  backup/restore and orphan-retention acceptance, real Modal inference, and
  RunPod/GPU path remain incomplete.

## Continuation refresh — 2026-11-12

- GitHub branch `codex/sites-modal-runner` is at `ea2cf5894a77dedd9e4a9d4b1f00a90dbf51c364`.
  The Site Worker accepts Modal Proxy Token ID/secret prefixes and reports
  provider health failure separately from disabled admission. Its 17-test
  Worker suite, build, artifact validation, and `git diff --check` passed before
  the change was committed and pushed.
- Modal's temporary one-hour deployment API token was revoked through the
  signed-in sidebar browser; reloading the API-token page showed no API tokens.
  The persistent Site Proxy Token remains configured in the hosted Site
  environment. Its capabilities response has not been rechecked against the
  corrected Worker version.
- The repository's machine policy still says `mode: parked` and forbids
  provider-secret references and live paid execution until the listed GitHub,
  prompt/context, workload, provider-contract, result-transport, and cleanup
  prerequisites are satisfied. Therefore no Site deployment, admission change,
  Sandbox start, or Runpod action was performed in this refresh.
- Remaining objective evidence: publish the corrected Site Worker only after
  resolving the repository activation-policy conflict; verify provider health
  and owner authorization from the ChatGPT tool path; diagnose the two recent
  failed Modal runs and add bounded failure diagnostics; complete operational recovery
  evidence; then independently satisfy and authorize Runpod GPU and paid-canary
  gates. The overall goal remains incomplete.

## Modal launcher fix refresh — 2026-11-12

- Repository branch `codex/sites-modal-runner` is pushed through
  `1c8c30d2270ca2bc7f35f3a988d66b4012be9a27`. The fix removes the root-required
  launcher from `modal/app.py` and lets Modal execute the image's fixed
  `python -I /work/inference.py` entrypoint as Dockerfile user 10001. Python
  compilation and `git diff --check` passed; the repository suite passed 559
  tests with 1 skipped; the Sites Worker suite passed 17/17. Independent code
  review found no actionable issue in this change.
- Modal CLI deploy returned exit code 0. The sidebar overview showed the app
  deployed just now and zero live Sandboxes. The temporary one-hour deploy
  token was deleted after deploy; the token-list page showed zero API tokens.
- The Site still reports Modal ready, admission disabled, and no available
  execution. No post-fix Sandbox was run in this refresh. Modal UI displayed
  `$0.01` usage this cycle. The overall goal remains open until authorized
  post-fix inference, recovery evidence, cross-account acceptance, Runpod GPU,
  and paid-execution gates are verified.

## Sites failure-diagnostic refresh — 2026-11-12

- Read-only ChatGPT tool calls verified the successful historical run
  `eacc26ff2ad54cf69a1ee7665325b197`: four generated tokens, 142 ms,
  `gpu_used=false`, identity/isolation checks passed, cleanup confirmed, and a
  verified 962-byte R2 artifact. The Runner acceptance record shows that this
  run used the local Runner under Sites Version 16, not Modal. It does not
  establish Modal inference success.
- Two subsequent runs failed with cleanup confirmed. The former Worker
  discarded the provider exit code, and the Modal log view for the later
  Sandbox had no entries. The cause remains unverified.
- Added bounded Worker failure codes for Modal exit status without exposing
  provider stderr. Site tests: 19 passed; build and artifact validation passed.
  Published Site Version 24 from source commit
  `c919b0047b203fb0c22b6dd7755934834e899f8f`; D1/R2 environment revision 22
  and public audience were preserved. Post-publish ChatGPT capabilities still
  report provider ready, admission false, and unavailable. No new Sandbox was
  started; live behavior of the new diagnostic remains to be verified during a
  separately authorized run.

## Current deployment and integration follow-up — 2026-11-12

- The authenticated Sites API currently reports production Version 24 from
  source `c919b0047b203fb0c22b6dd7755934834e899f8f`, public access, and the
  existing D1/R2-backed Site URL. A fresh ChatGPT capability call identifies
  the route as `modal_cpu`, with provider health ready but admission disabled
  and `available=false`.
- The current Sites Worker has a fixed Modal CPU path. RunPod REST v2 exists in
  the offline core library, but no RunPod provider route is exposed through the
  Sites MCP tools yet. Live RunPod, result transport, and cleanup gates remain
  open.
- The Modal Starter account cannot create Service Users without a Team upgrade.
  The approved main-scoped deployment credential was therefore unavailable;
  no plan change or Workspace-wide token was used. The latest source delta
  changes the Sites Worker, not the Modal app, so it had no Modal code to
  redeploy.
- Remaining work: diagnose the two historical Modal failures before reopening
  CPU admission; verify the new diagnostic on a bounded live run; complete
  recovery, cross-account, and backup/restore acceptance; build and review a
  separately gated RunPod route through Sites; then satisfy live GPU, cleanup,
  and spend evidence. The goal remains incomplete.

## Latest source and runtime follow-up — 2026-11-12 12:35 UTC

- Repository branch `codex/sites-modal-runner` is clean and pushed through
  `d1dd4fe2bbaf220e24fe1c1f97f958491a3d5674`. Its preceding commit
  `d2969a4` corrected Modal Sandbox cost disclosure and added the D1 cost-ceiling
  migration; `d1dd4fe` adds a bounded preflight line diagnostic that never
  returns provider stderr to ChatGPT. Worker tests passed 21/21; Site build,
  artifact validation, and synthetic diagnostic trace passed. The focused
  security diff review reported no findings; its scan warned that the worktree
  changed during review, so the final trace-scope narrowing was also manually
  inspected.
- Production is still Sites Version 27, source
  `64d2646815be198b0173877b821264cf3efc10a6`, environment revision 27.
  Capability reports Modal ready, admission disabled, and unavailable. The
  latest live run `b3380814d0854d93a5d978799d670013` failed with exit code 2;
  cleanup was confirmed, no artifact was produced, and the exact failed check
  remains unknown. A new read-only run-list reconciliation also found
  `0f2a3ddaa7da40648600bae21ccd9ed1` (11:25 UTC) with the same failure and
  confirmed cleanup; its deployment and approval provenance are unknown. The
  diagnostic deployment at 12:49 UTC is recorded below.
- The previous one-run authorization was consumed by that failed attempt.
  Repository policy requires current explicit authorization per run. No
  current authorization exists for a new 30-second CPU-only diagnostic run.
  Keep admission closed; do not start a Sandbox until the run has separate
  current authorization.
- GitHub's connected status and workflow-run reads returned no checks for
  `d1dd4fe`; the local `gh` Actions query was blocked by GitHub API rate limit.
  Do not treat this push as having passed remote CI.
- RunPod REST v2 remains offline library functionality only; the Sites Worker
  exposes no RunPod route. RunPod GPU and paid execution remain parked behind
  the activation prerequisites in `policies/repository-state.yaml`. Separate
  account isolation, recovery, paired D1/R2 restore, and the approved public
  plugin distribution route also remain unaccepted.

## Modal bounded-diagnostic deploy — 2026-11-12 12:49 UTC

- The user authorized a one-hour Workspace API token, deployment to `main`, and
  immediate token revocation. Modal Starter does not provide an environment-
  scoped deploy token. The token was passed to the Modal CLI only through
  process environment variables; it was not written to the Modal local profile
  or repository. The pinned Modal CLI 1.6.3 and repository FastAPI 0.128.2 were
  used from a temporary `uvx` environment.
- The first deploy attempt stopped at import because the temporary CLI
  environment lacked FastAPI. No Sandbox was started. Adding the pinned FastAPI
  dependency allowed `modal deploy --env main app.py` to return exit code 0.
- The Modal dashboard then showed `gpu-control-sites` deployed just now, with
  zero live containers and zero live Sandboxes. The bounded preflight diagnostic
  from `d1dd4fe` is now deployed, but it has not yet been exercised by a new
  inference. No control API health request or Sandbox call was made in this
  deploy step.
- The one-hour token was deleted immediately afterward. Reloading the API-token
  page showed zero API tokens. The Modal dashboard displayed `$0.04` usage this
  cycle; the `$1` Workspace usage limit was last confirmed at 12:35 UTC. Do not
  attribute the displayed usage to this deployment alone.
- Sites remains Version 27 with Modal admission disabled. Another live run
  requires its own explicit authorization. RunPod/GPU and paid execution remain
  parked, and the overall goal remains incomplete.

## Repository integration refresh — 2026-11-12 14:05 UTC

- GitHub still reports `main` at `24ecb9bba0264c5370b2a5d94d2fe373e4afeb9e`.
  The remote `codex/sites-modal-runner` branch is at
  `569a9a39f8c359cce28cc0be9c3e1cf626252227`, with a clean local worktree.
- The current branch descends from the open Draft PR #58 head
  `80c3fcaa9e7a9924200a64e8d623556af0679bb0` by 15 commits. The incremental
  diff since that head is 20 files (1,059 insertions, 139 deletions). GitHub
  search found no pull request using `codex/sites-modal-runner` as its head;
  the pushed candidate is therefore not merged or under PR review.
- PR #58 remains an OAuth/Gateway change, while this branch carries the Sites
  architecture pivot and current Modal work. PR #66 is another open Draft
  stacked on PR #58; it is not this branch and does not review this candidate.
  Preserve the stack relationship when preparing an integration proposal; do
  not treat a push or a neighboring PR's checks/review as evidence for this
  branch.
- The current candidate has local regression evidence recorded above, but no
  exact-head GitHub checks, P0 repository-wide security review, Modal inference
  success, or RunPod Sites/GPU acceptance. Production Modal admission remains
  disabled; repository mode remains `parked`.

## Continuation refresh — 2026-11-13 03:28 UTC

- PR #68 remains an open Draft at exact head
  `325601324bff0a8dc8a25f9191e66af66b8e367e`. Its exact-head CI and bridge
  checks passed in runs `43270977339` and `43270977373`; the PR body now includes
  the completed source-only Codex Security diff review and its one conditional
  P3 finding. No provider call or deployment occurred.
- Implemented an owner-authenticated Site confirmation page for the exact
  Modal CPU plan, a D1 short-lived challenge and one-use authorization record,
  pre-provider authorization checks, and atomic consumption with run
  reservation. Confirmation events are not cryptographic proof of manual
  browser interaction. The new migration and Worker source remain unpublished.
- Local validation: 27 Sites Worker tests, Worker artifact build/validation,
  `git diff --check`, and fresh SQLite application of migrations 0000–0005 with
  clean foreign-key checks passed. Exact-head CI and security review for these
  new edits are not yet available.
- Remaining: push this source update; complete the exact-change security review
  and CI; finish the repository-wide P0 audit after reconnecting with a managed
  read-only filesystem profile; obtain independent PR review; then apply the
  D1 migration and publish only with admission disabled. Verify the actual
  ChatGPT owner confirmation and separate-account denial before rechecking
  spend and requesting a new one-run authorization. The last Modal run still
  failed with exit code 2 and cleanup confirmed. RunPod/GPU and paid execution
  remain parked, so the overall goal is incomplete.
