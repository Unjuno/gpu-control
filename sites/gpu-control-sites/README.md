# GPU Control Sites

Public ChatGPT MCP Site source for `Unjuno/gpu-control`.

ChatGPT Sites and compatible external MCP clients connect to one owner-scoped
control plane. External clients use owner-bound OAuth and share plans, budgets,
runs, artifacts, and cleanup records; see [MCP_CLIENTS.md](MCP_CLIENTS.md).
That path requires the OAuth migration and deployment and is not live just
because it is present in this repository.

## Source and release status

See [project status](../../docs/STATUS.md) for the deployed versions and
[owner-selected ZeroGPU evaluation](../../docs/acceptance/2026-12-26-owner-zerogpu.md)
for the scope of the authenticated test. Older hosted-state notes below
describe their recorded versions. Inspect current provider gates before
each experiment, including those that previously succeeded.

Read [the repository architecture map](../../docs/architecture/repository-map.md)
for source ownership and state authority, and
[the refactoring backlog](../../docs/architecture/refactoring-backlog.md) for
the product and architecture acceptance sequence.

## Historical hosted-state snapshot — last recorded 2026-11-14

The following provider, environment, token, and run details are a dated
historical record. They have not been refreshed for 2026-11-28 and must not be
used to infer today's live Site, billing, provider readiness, or acceptance.

- Live URL: <https://gpu-control-sites.unjuno.chatgpt.site>.
- Site Version 34 is live from source commit
  `18339d5106ff148d0ec4b3acf8da64791b69d54f`; its published environment
  revision is 39 and deployment `appgdep_6af8a25b69b08191a7d67795a7b571ac`
  succeeded. Platform access is public, with an owner account ID allowlist
  enforced for MCP operations. Cross-account denial and trusted provenance of
  the platform-injected identity are not independently verified.
- State and artifacts use Sites D1/R2 bindings `DB` and `BUCKET`. ChatGPT
  capability and experiment-list calls succeeded from the connected owner
  account. Modal is configured and authorization storage is ready.
  `CPU_WORKLOAD_ADMISSION_ENABLED=true` in environment revision 39. The
  corrected Modal endpoint is deployed, but provider health and post-correction
  inference have not yet been verified.
- Only `tiny-stories-inference-v1` is exposed: maximum 30 seconds, one
  in-flight run, estimated Sandbox cost `$0.0013`, and a declared `$0.01`
  per-run Sandbox CPU/memory ceiling. The currently deployed Sandbox had CPU
  and memory limits displayed as `None`; its `cpu=1` and `memory=512` values
  were requests, so bursting could exceed that declared dollar ceiling. Current
  candidate source now sets request=limit to 1 physical CPU core and 512 MiB,
  fingerprints both limits, and documents CPU throttling and memory OOM failure.
  Current Site environment revision 39 registers fingerprint
  `8a786eb77ff845ed053ce939a4f4601705c01defb2b6fab7c1dd804ca04b09c5` and image
  digest `sha256:f0e1bbd44e0bd475dc2f19a548a96e041fc9cb48fc4160d4c0c4de02b0e00541`.
  Modal control-function charges remain outside the per-run Sandbox ceiling. A
  one-use confirmation is required for each exact plan.
- The five most recent Modal-origin runs failed with `MODAL_WORKLOAD_EXIT_2`
  or `MODAL_WORKLOAD_FAILED`; each reports cleanup confirmed and has no result
  artifact. The newest inspected sandbox failed after 247 ms on November 12,
  before the November 14 Modal API deployment, and had no logs. A local
  OrbStack reference-container smoke passed with the fixed bootstrap, but a
  successful inference on the current Modal deployment is not yet accepted.
  Earlier successful records used the retired local Runner and are not Modal
  acceptance.
- The Modal `main` app was redeployed from PR #68 candidate
  `3eb2ab5d218b06c2559fd22088e1a4763fc78521`; the deployment completed
  successfully without starting a Sandbox. The control function currently has
  zero live containers and zero running calls. Its displayed limits are 1 CPU
  request with default CPU limit, 512 MiB memory request with no memory limit,
  and a 60-second timeout. These control-function settings and charges are
  separate from the hard-limited Sandbox workload.
- Account-specific usage and balance details are intentionally omitted from
  this public repository. Check current provider limits before execution. The
  Workspace API-token list shows zero active tokens after the temporary deploy
  token was revoked. The user's `$1`
  testing authorization is aggregate, not per run. Control-function charges
  count toward the Workspace limit but are not included in the Sandbox
  estimate. Keep the Workspace hard limit in place.
- The current owner prepared a fresh exact CPU plan, but its confirmation page
  required a ChatGPT sign-in in the browser. No health call or Sandbox request
  was issued from that plan; the five-minute plan expired before owner
  confirmation. CPU admission is enabled under the Workspace `$1` cap and
  exact-plan, one-use confirmation. Sign into the Site, then prepare and confirm
  a fresh plan before any provider call.
- The former macOS Runner, its Worker routes, and its bearer secret are retired.
  RunPod is not connected to the Site Worker; GPU and paid execution remain
  parked. Vercel and Neon/PostgreSQL are not target runtime dependencies.
- See [current Site acceptance](../../docs/acceptance/2026-11-13-sites-v33-live-refresh.md),
  [Modal deployment acceptance](../../docs/acceptance/2026-11-13-modal-main-deploy.md),
  and [latest Modal local smoke and live gate](../../docs/acceptance/2026-11-14-modal-local-smoke-and-live-gate.md).

## MCP write authorization and owner-training source — PR #70 candidate

PR #70 uses a destructive MCP write action for exact-plan authorization and
adds an owner-selected GitHub repository training path. A client may show its
own native write approval UI; the backend binds the resulting tool call to the
exact owner plan and one-use authorization. The current source
pins a repository commit, validates its `.gpu-control/experiment.json` and
hash-locked requirements, prepares a bounded Modal GPU plan, and binds submit to
the authenticated Site owner and one-use authorization. The tool descriptions
and the operator Skill are intended to let the agent carry registration IDs
internally. PR #70 remains an unmerged source candidate; the historical Site
snapshot above does not prove this path is deployed or accepted. See the
[architecture map](../../docs/architecture/repository-map.md) and [ChatGPT
workflow](../../docs/architecture/chat-operations.md) for source behavior and
its remaining release gates.

## Target execution architecture

The Site is the shared MCP product and control plane for ChatGPT and compatible
authenticated clients. The compute providers are exactly Modal, RunPod,
Kaggle, and Hugging Face. Each stays behind separate authorization, pricing or
free-quota, availability, result-integrity, and cleanup gates. D1/R2 lifecycle
data is authoritative.

### Modal provider adapter (source candidate, disabled by repository policy)

The source includes a fail-closed Sites-to-Modal-adapter transport for the
Kaggle/Hugging Face extension and selected-repository Modal training. It is not
enabled merely by publishing this Site. PR #70 requires forward D1 migrations
through `0033_github_installation_user_authorization.sql`. Configure
the Site only with `PROVIDER_ADAPTER_URL` (the authenticated Modal HTTPS
origin), `PROVIDER_ADAPTER_KEY_ID`, and secret
`PROVIDER_ADAPTER_HMAC_KEY_B64`, plus the adapter-specific Modal proxy token
pair. Legacy `GATEWAY_*` configuration is rejected.
Railway, Neon, Vercel, PostgreSQL, and a separately hosted Gateway are not part
of this execution path.

Every delegated request binds the authenticated Sites owner, canonical tool
name, exact arguments, a 60-second validity window, and a random nonce. The
adapter rejects replay before dispatch. Transport authentication alone is
deliberately insufficient for `experiment_submit`. Sites stores the exact
owner-bound provider plan and opaque provider handle in D1, creates one
short-lived MCP write authorization, and binds it to the run before the
provider can queue work. Transport retries reuse that same authorization and
cannot bind it to another run. Do not advertise live Kaggle/Hugging Face before
deployment, quota checks, private artifact/Space checks, and end-to-end
recovery acceptance are complete.

```text
MCP client -> Sites MCP Worker -> owner-scoped D1/R2
                    -> exact-plan destructive write action -> one-use D1 authorization
                                    -> authenticated Modal CPU function
                                    -> fixed Modal T4 canary function
                                    -> RunPod REST v2 after paid gates pass
                                    -> signed/replay-safe Modal provider adapter
                                       -> Kaggle training -> private HF artifact
                                       -> private ZeroGPU evaluation
```

### Modal GPU candidate

The candidate source registers `modal-gpu-vector-add-v1` as a fifth execution
route across the four target services. It is not a generic GPU shell: the
separately deployed Modal app embeds one reviewed CUDA vector-add kernel, fixes
the GPU to one T4, blocks networking, attaches no secrets, uses single-use
containers, pins the amd64 Debian base manifest, binds a deterministic build
digest into the plan/result, and has a 30-second timeout. Sites prepares an
owner-bound exact plan, requires a destructive MCP write action, binds a maximum
one-hour Workspace usage/charge/limit/T4-price evidence record, and reserves
`$0.01` from the shared Sites D1 Modal-compute ceiling of `$30` per UTC month
and `$1` per run. Migration `0032_modal_compute_budget.sql` carries forward
the prior CPU, fixed-GPU and training reservations into one ledger. The submit
claim and reservation are atomic, and a workspace lease is held through
provider-confirmed terminal cleanup. Admission stays closed unless
`MODAL_GPU_WORKLOAD_ADMISSION_ENABLED=true` and the D1 admission bit is enabled.
The Sites D1 ceiling is separate from Modal's Workspace billing controls; it
does not include Modal control-function charges, Kaggle/Hugging Face provider
adapter hosting, external-provider costs, or unrelated Modal usage.

Offline Worker, adapter, GPU-backend, canary, packaging, migration, and artifact
tests pass for this candidate. This is not live acceptance. The payment-method
requirement was recorded on 2026-11-14 and must be rechecked before any current
provider or billing claim. No GPU call is authorized merely by publishing the
Site.

The browser confirmation page remains as a fallback. The new ChatGPT path must
not infer approval from a prompt or plan preparation alone; the submit tool is
marked destructive and the tool call contains the exact plan fields shown to
the user for confirmation.

No caller may choose arbitrary code, an image, a command, a provider URL, a
secret, or an owner ID. Provider call IDs and results must be bound to the
persisted run, plan fingerprint, and registered workload before they can change
run state or become retrievable artifacts.

## Retired local Runner

The former macOS LaunchAgent was unloaded, its local runtime was removed, and
its two Keychain credentials were deleted. Do not restore or use that path, ask
for a macOS password, or enable `RUNNER_BEARER_TOKEN` for a local poller. The
legacy `/runner/*` Worker routes and the obsolete Site secret are removed from
the current Site source/runtime. Historical run and artifact records remain
untouched.

## Source layout

- `worker/mcp_tool_contract.js`: canonical MCP names, schemas, descriptions,
  output contract, and tool annotations.
- `worker/index.js`: MCP transport, authentication, and composition
  root for D1/R2 domain modules.
- `drizzle/`: append-only D1 schema migrations.
- `modal/`: authenticated Modal control API, fixed GPU canary, provider adapter,
  and selected-repository training candidate. Sandboxes remain pinned,
  bounded, and isolated from provider credentials.
- `workloads/tiny_stories_inference/`: pinned workload and container recipe.
  Provider-specific packaging must verify the source and model digests before
  use.
- `workloads/third_party/llama2.c/`: the pinned upstream C inference source
  and its license.
- `../../workloads/runpod-gpu-canary/`: fixed RunPod Serverless GPU worker.
  It accepts only an owner-approved execution binding, returns HMAC-bound
  evidence, and relies on RunPod's per-job timeout and scale-to-zero lifecycle.
- `scripts/`: static Worker import-graph validation and exact reachable-module
  packaging, plus artifact validation.

## Verification and acceptance

Past end-to-end CPU runs through the local Runner are historical evidence only.
Their exact inputs, outputs, checksums, and cleanup observations are retained
under `docs/acceptance/`. Current provider readiness must be established through
the ChatGPT Site itself. The staged plan and acceptance criteria are in
[`../../docs/SITES_MODAL_RUNPOD_DELIVERY.md`](../../docs/SITES_MODAL_RUNPOD_DELIVERY.md).

The migration directory is append-only after publication. Do not erase D1/R2
records or rewrite historical acceptance evidence during provider migration.

## MAP-44M training

The training tools are scoped to the authenticated Sites owner. Register the
reviewed `unjuno/model-as-a-paper` GitHub commit with `training_register`.
Omitting optional training settings selects `papers`, `map44m`, and a maximum
of 100,000 steps; `dataset`, `run_name`, and `steps` may be set on registration.
The execution entrypoint, L4 GPU, image, corpus/checkpoint Volumes, and Modal
credentials remain selected by the server. No shell command or image can be
provided through MCP. Use `training_prepare` with the returned registration ID;
the server supplies the reviewed runtime, execution profile and cost ceiling.
Use a fresh idempotency key per intended execution when one is needed for
recovery.
The returned plan binds source, image, GPU, dataset, run name, step ceiling,
runtime, and cost ceiling before `training_submit` accepts its exact
`approved_plan`, run ID, and fingerprint. `training_submit` is the single
billable write action. For MAP-44M and owner-selected GitHub training, the
exact MCP submit call is the per-run authorization checkpoint; the connected
MCP client may display its native write confirmation. The Site records
short-lived evidence bound to the owner, plan, control-plane SHA, source,
image, Modal function, runtime, and budget, then consumes it with the one-use
dispatch reservation. No separate Site browser confirmation or Modal login
is required for these plan kinds.

Use `training_status` to recover a submitted run, including after an
ambiguous submit. Avoid creating a new plan to retry an uncertain run.
`training_cancel` cancels a prepared plan or requests stopping the Modal
call. Poll status after requesting cancellation. A succeeded result contains
the checkpoint size and SHA-256. `training_checkpoint` reads bounded
base64 ranges for an authenticated client to reconstruct and verify; a typical
model checkpoint is too large to copy through a chat transcript.

## Owner-selected GitHub source (PR #70 source candidate)

For the single-owner ChatGPT Site, set `GITHUB_APP_OWNER_LOGIN` to the GitHub
account already authorized to install the private GPU Control App. The owner
calls `github_connection_start`; the server finds that account's existing App
installation through the App's own signed API identity and binds it to the
already-authenticated Sites owner. It does not request another GitHub user
OAuth login. The App installation must grant only Contents read and Metadata
read. GitHub installation tokens are minted with the requested repository
scope and are never returned to MCP or passed to training code. If the account
has no installation, the connection fails with a specific reason; it does not
silently fall back to another GitHub account. OAuth-based links remain for
deployments that do not configure `GITHUB_APP_OWNER_LOGIN`.

`github_repositories` lists the current repositories available to that
installation. For an All repositories installation, this includes future repos
as well. `training_register`
accepts the repository name and pins its current default-branch commit. The
server creates the registration ID. For a run request, `training_prepare`
validates the manifest and lockfile at that immutable commit while also
checking the runtime, GPU, quote, and budget. Use `training_inspect` for a
detailed diagnostic or inspect-only request. The short-lived source token is
scoped to that one repository and is never returned to MCP or passed to
training code.

The source candidate continues through manifest inspection, preview, expiring
plan preparation, exact MCP-client write confirmation, owner/monthly and
per-run reservation, authenticated Modal adapter dispatch, trusted source
staging, isolated GPU execution, bounded result retrieval and cleanup evidence.
The source manifest contract is `.gpu-control/experiment.json`; the workload
does not provide a Dockerfile or arbitrary shell command. This branch also
contains an owner-selected Kaggle route, using a bounded Modal CPU staging step
before a free Kaggle GPU job. That is a candidate implementation, not proof of
a live end-to-end run; staging can incur Modal charges. Hugging Face and RunPod
fixed workloads do not imply arbitrary-repository support.

For Python packages using relative imports, a free-provider manifest may set
`entrypoint` to `src/example/train.py`, `pythonpath` to `["src"]`, and
`entrypoint_module` to `example.train`. The pinned source file must match that
module; ambiguous shadowing is rejected. The same fields work in an explicit
plan-bound manifest without modifying the repository. This is candidate source,
not evidence that Kaggle or ZeroGPU has executed the project.
If the repository already contains GPU Control metadata, an explicitly supplied
manifest and lock replace those two metadata files only in the private staged
snapshot. The source commit and repository are unchanged; the exact supplied
metadata and its hashes remain bound to the run plan.

Kaggle stage-stop evidence and the sender precreation fence preserve the prior
run's reserved budget and leave cleanup unconfirmed. If a private Dataset was
already created, its sender must also be confirmed stopped before a fenced
kernel sender can release the active-run lease; the Dataset remains retained.
A terminal observation alone must be at most 60 seconds old and must
match the immutable kernel version and both stopped sender Sandboxes.
A successful version 1 observation made after all three controls stopped
can also resolve the active lease later if the matching validated result
was saved with exit 0 and a metrics checksum. A stale observation without
that result stays blocked. An unresolved earlier request stays protected.
The NvidiaTeslaT4 provider machine is T4 × 2. A plan requesting one GPU
does not prove that either or both devices were used.
The observation is not evidence of Dataset or Volume deletion, GPU usage,
settled cost, or overall cleanup.
The optional
`OWNER_KAGGLE_STOPPED_FENCE_ENABLED=true` active-lease exception must remain off
until the matching adapter, sender fence and D1 migrations through 0061 have
been deployed and verified together. Older runs without exact stop evidence
remain blocked; this mechanism does not delete retained private volumes.

This is candidate source, not a live capability. The code may report
`CUSTOM_TRAINING_RUNTIME_NOT_CONNECTED` when runtime image/quote settings are
absent; `OWNER_TRAINING_ADMISSION_ENABLED` is a separate gate. Keep admission
off while repository mode is parked. Release requires exact-head review and
CI, required D1 migrations, verified runtime/account limits and a fresh
owner-authorized ChatGPT GPU lifecycle with result and cleanup evidence.

`modal/build_owner_training_image.py` defines the fixed Python 3.12 GPU
Sandbox image and prints its immutable Modal image ID after a build. Running it
requires the project's pinned Modal SDK and an authorized Modal workspace; an
image build can consume compute. The `--commit` argument must be the reviewed
full HEAD SHA; runtime files are copied from that commit and their SHA-256
digests are printed with the image ID. The builder does not independently
verify the active workspace or enforce a dollar cap: do not run it until the
target workspace and the remaining authorized budget have been verified and
a provider-side cap sufficient for the authorized total is in place. It does not deploy the adapter or start a
training run. The resulting image supports Python 3.12 only. Set
`OWNER_TRAINING_RUNTIME_PYTHON_VERSION=3.12` alongside its image ID in both
Sites and the adapter; the plan and adapter reject a different manifest Python
version. Admission stays disabled until the image, runtime and release gates
are verified. Do not reuse the MAP-specific image without verifying its contents.

For deployment, build the reviewed MAP source with
`workloads/map-training/build.sh` and provision the private corpus and
checkpoint Volumes referenced by `modal/map_training_app.py`. The selected
corpus must be available as a direct child of `/corpus` (the default is
`/corpus/papers`). The app and signed adapter need
the same `MAP_TRAINING_SOURCE_SHA`, `MAP_TRAINING_IMAGE_DIGEST`,
`MAP_TRAINING_RUNTIME_SECONDS`, `MAP_TRAINING_HOURLY_MICROUSD` and
`MAP_TRAINING_QUOTE_EXPIRES_AT` as Sites. Set
`MAP_TRAINING_CONTROL_PLANE_SHA` to the exact Sites source commit in both Sites
and the signed Modal adapter; it is required to bind the one-use authorization
to the running control-plane revision. Apply D1 migrations before updating
the Worker. Set the checked pricing configuration to expire within 30 days.
For a privately built Modal image, set `MAP_TRAINING_MODAL_IMAGE_ID` to the
immutable `im-…` ID in all three components instead of setting a GHCR digest.
The existing MCP field `image_digest` carries that ID in this mode.
Each prepared plan still expires within 10 minutes. Keep admission disabled until the image, dataset, workspace
billing limit, and exact execution authorization have been verified.
Sites requires `MAP_TRAINING_MONTHLY_MICROUSD`; its ledger reserves the full
per-run ceiling and is independent of Modal billing.

The owner-confirmed MAP route also requires the operator-observed
`MAP_TRAINING_ACCOUNT_EVIDENCE_JSON` binding. It must describe the `unjuno`
`main` Workspace, the exact `$1.00` usage limit, L4 hourly price matching
`MAP_TRAINING_HOURLY_MICROUSD`, current credit use and charges, and a
verification time no more than one hour old. Its `evidence_id` is SHA-256 of
the canonical JSON object with that field omitted. Evidence must leave room for
the full plan ceiling plus one cent. The exact evidence is included in the
owner-confirmed plan and checked again before dispatch; stale, changed, or
over-budget evidence blocks execution. This is an operator-supplied account
observation, not a live billing API attestation. Keep MAP admission disabled
until this evidence and the independent account-side limit are verified.
