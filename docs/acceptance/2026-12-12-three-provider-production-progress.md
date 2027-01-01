# Three-provider production progress — 2026-12-12

This record describes readiness work, not a successful owner-repository GPU run.
No Kaggle, Hugging Face, RunPod, or Modal GPU job was started during these checks.

- Sites version 121, sourced from its mirror commit `0600e5130b5ccc75687128e3eeca7051dcc58de9`, was published. Existing migrations through 0052 matched the candidate, and an offline forward migration passed. The authenticated training list and health endpoint responded successfully.
- The provider adapter was deployed from GitHub commit `d89d39546564248ea7bcf3bd4fb00bf3bf426408`, preserving the existing owner-training profile. The configured Modal profile continued to match the Site after deployment. This is not a Modal GPU retest.
- Sites environment revision 77 pins the current Kaggle staging image and enables Hugging Face quota observation. Kaggle Sites submission flags and the owner RunPod release flag remain unset. No provider budget was changed.
- Kaggle accepted a non-executable plan for `Unjuno/model-as-a-paper` at `201099cb37708949cc0531872ede272ab519e70d`; no staging or job was submitted. The diagnostic plan was later cancelled with cleanup `not_required` because its pinned adapter image changed. A fixed CPU-only quota diagnostic returned HTTP 429 during temporary control-token generation. The suggested cooldown does not prove when the provider limit clears. Do not repeat an uncertain previous kernel submission.
- The existing RunPod key received HTTP 403 on read-only endpoint listing, the configured endpoint's management read, and the GPU catalog. This does not establish the full scope or validity of every other key. The existing browser session remained at two-step verification. No endpoint or GPU job was created.
- The existing dedicated Hugging Face credential matched the `Unjuno` user, read the private owner-evaluation Space, and returned approximately 296 seconds of ZeroGPU quota with zero reported overquota usage at observation time. A fixed CPU diagnostic of the newly built adapter image returned `quota_state=sufficient` and `configured_account_match=true`; it explicitly reported `isolation_verified=false` and `execution_available=false`. This does not prove the deployed MCP-to-Space execution path or a provider-enforced spending cap.
- These diagnostics used short-lived CPU Functions; their Modal apps reported stopped. Exact per-call costs and individual provider-side resource cleanup were not independently established.
- A later fixed CPU-only quota read used the existing Kaggle account credential inside a trusted, Modal-access-restricted single-use Function. It matched the personal account and reported 107,980 GPU quota seconds remaining. It did not mint a token or submit a job, and it does not resolve the temporary control-token issuance 429 or prove capacity.
- An independent `codex exec review --base main` ran under the CLI's read-only sandbox against commit `65a6a769`. It reported no discrete actionable correctness defects. Its test attempt had one temporary-directory permission failure caused by the read-only sandbox; normal CI and the earlier unrestricted local suite passed. This general review is not the unavailable dedicated Security Review subagent or a completed provider isolation audit.
- A subsequent dedicated read-only security review reported one Medium finding: the configured RunPod policy has no monthly cap, so multiple individually bounded runs can accumulate spending. The owner previously explicitly selected no RunPod monthly cap; the $1 per-run ceiling is not a cumulative limit or a guarantee of provider charges. The candidate now also accepts and enforces an explicitly configured finite monthly value across registered and owner-selected reservations. The existing production budget was not changed, and this change does not itself provide a user-facing budget editor or impose a cap on the current unlimited policy. Other targeted boundaries had no confirmed findings in the review; the large diff and provider lifecycles were not exhaustively reviewed.
- A focused independent read-only security re-review of code commit `b1fd4621` reported no further actionable branch-introduced findings. It statically checked both directions of finite-budget aggregation and noted that live provider behavior, deployment configuration, credential stores and concurrency were not independently verified. The release candidate's build, migration check, 589 local tests and eight GitHub checks passed.

Remaining: an independent security review, Kaggle credential issuance recovery and duplicate-safe real GPU acceptance, a verified Hugging Face owner-code isolation boundary, and a RunPod management credential/endpoint plus real GPU acceptance. The large RunPod multipart path and actual R2 behavior also require live verification. Keep all unknown cleanup and GPU evidence explicitly unconfirmed.

## 2026-12-15: production Kaggle preflight diagnosis

Sites version 124 was republished with environment revision 79 enabling the
owner Kaggle submission preflight, dataset and kernel stages, output reads,
and isolated ephemeral control-token mode. Other configured values were not
removed. Owner authentication, the exact plan, cost reservation and provider
readiness checks remain required. The ChatGPT MCP saved a fixed MAP-44M
plan (`a75852a9d4154e1b9583fcd8a0c36951`) and one submit attempt returned
`KAGGLE_GPU_QUOTA_UNAVAILABLE` before any GPU submission.

A separate restricted CPU diagnostic minted a temporary control token and
called the already deployed quota and kernel-scope workers. Both raised
`owner_kaggle_scratch_unavailable`. A credential-free Modal diagnostic showed
`/dev/shm` is tmpfs, but its reported capacity was hundreds of gigabytes,
exceeding the current 64 MiB scratch ceiling. Linux process-observation
features were present. Creating a separate 64 MiB tmpfs with `mount` was not
permitted. A cgroup v1 memory-limit read exposed a much larger host-scale
limit rather than a verifiable 64 MiB boundary. No quota gate was bypassed,
no Kaggle GPU job was started by this submit attempt, and no claim is made
that the user's actual allocation is unlimited.

The solution needs an independently enforced per-worker scratch bound that
works on Modal, followed by a fresh end-to-end preflight and the same run's
status reconciliation. Do not treat a large reported tmpfs as bounded merely
because the worker requested 1 GiB of memory.

An additional CPU-only experiment used a disposable gVisor Sandbox with an
explicit 128 MiB hard memory limit: writes to `/dev/shm` were stopped by the
limit, and the Sandbox was confirmed stopped. An equivalent Modal Function
was repeatedly restarted after OOM despite `retries=0`; its test app was
explicitly stopped and later observed stopped with zero tasks. Modal's
[failure documentation](https://modal.com/docs/guide/retries) says deployed
Functions can retry container crashes indefinitely. A hard memory cap on the
existing Function alone is therefore not an adequate retry or cost boundary.

A separate 512 MiB hard-limited gVisor Sandbox ran the fixed Kaggle quota
readback using only a temporary control token and Kaggle network access. It
reported the expected personal namespace and a sufficient GPU quota, and its
termination was confirmed. The new fixed sandbox readback entrypoint was then
tested the same way with the same outcome. These CPU diagnostics do not prove
the production orchestration, bounded cost of repeated reads, output recovery,
or full Kaggle MCP lifecycle. The Sandbox route is not yet wired into the
deployed adapter.

The candidate adapter now has an opt-in Sandbox orchestration path, still
disabled by default. Its exact orchestration returned a verified personal
Kaggle quota through a live temporary Sandbox. However, reading the prior
`6271e89fcc79ec2adb300f95f0c7ed66` kernel status and output through that same
path returned `PROVIDER_READBACK_FAILED`; the cause has not yet been isolated.
No GPU job was submitted by these read-only probes. Do not enable the new
path for production submission or claim complete result recovery on the basis
of the successful quota check alone.

The subsequent investigation found that Kaggle's exact kernel pull resolves
the requested default image to
`gcr.io/kaggle-private-byod/python@sha256:fc720c15545eb096a510e1f085b17fc118387a007599424d953a4f327b71cacf`.
The official [Kaggle GPU image releases](https://github.com/Kaggle/docker-python/releases)
identify that repository as their GPU image repository. The previous verifier
rejected every nonempty image, so it rejected this provider-resolved digest.
The candidate now accepts only this exact official repository with an immutable
lowercase SHA-256 digest; arbitrary registries, mutable tags and malformed
digests are still rejected. This is not an attestation that the image digest
was pinned before execution.

With that fix in the same disposable Sandbox route, the exact prior kernel's
private status read returned `complete` and the output read returned its
metrics and a checkpoint descriptor, explicitly `cleanup_pending` and
`gpu_used=null`. One 24 KiB checkpoint chunk was recovered with the same
descriptor; it remains unverified until the whole file's SHA-256 is checked.
The 178,349,951-byte checkpoint exceeds the normal single-read ceiling, and
full artifact recovery, production deployment, total read cost and provider
resource cleanup remain unverified. No new GPU job was submitted.

The Sandbox path also read the first 960 KiB internal page of the same
checkpoint, returning the expected offset and descriptor. It does not verify
the full file: the checkpoint is approximately 178 MB and the current
pre-cleanup provider read limit prevents a complete immediate round trip.

An independent Security Review was attempted twice under a read-only CLI
profile. Both attempts failed before review because the configured
`gpt-6.3-astra` model was unavailable to the active ChatGPT account. No
independent findings or approval were produced by those attempts; CI and the
live read-only tests do not replace that review.

The checkpoint-export prototype reserves its own amount under the shared
per-run ceiling. Existing Kaggle plans reserve the full configured maximum for
staging, leaving no room for any export reservation. The candidate adds the
optional `OWNER_KAGGLE_STAGE_MAX_MICROUSD` setting: when configured, new Kaggle
plans reserve that smaller amount only if it covers the full fixed Sandbox
estimate and does not exceed the existing per-run maximum. Existing plans and
deployments retain their prior amounts; this does not enable the export path or
change the production budget by itself.

The candidate now includes a fixed checkpoint-export Sandbox launcher with a
300-second deadline, explicit 2 GiB hard memory limit, a fixed network-domain
list, separate Kaggle and Hugging Face credentials, and a deterministic
owner/run-bound name. It requires a caller's durable claim and cost reservation;
the launcher is not connected to a public route. On an uncertain create or
stdin write it does not retry. A CPU-only, network-disabled Sandbox confirmed
the stdin/EOF and stopped-state behavior with an intentionally invalid request.
No checkpoint was uploaded and no Hugging Face transfer, network allowlist,
production recovery, or end-to-end budget behavior was live-verified.

The configured Hugging Face artifact credential was subsequently used for a
read-only check of `Unjuno/gpu-control-orbitune-artifacts`: the repository was
private and the exact prior diagnostic run's checkpoint path did not exist.
No file was uploaded. Offline launcher tests additionally exercise the real
owner and destination binding validator before Sandbox creation. This does
not establish write permission, complete checkpoint export, or authorize an
export without an owned durable run and reserved budget.

The candidate adapter now also has an opt-in, signed internal export-start
route with an additional persistent one-shot claim keyed by the exact run.
The route is disabled by default and the Site has not yet been connected to
it. Tests verify that a different owner cannot claim it, invalid configuration
cannot start it, and a lost response cannot trigger a second launch. This is
not evidence of a successful private Hub upload or safe production rollout.

The candidate now also has internal inspect/reconcile operations. They bind
the same owner, run, plan and checkpoint descriptor, look up only the exact
named and tagged sender, and accept a bounded receipt only after the same
Sandbox reports a successful terminal exit. An independent CPU-only probe
confirmed that a named Sandbox associated with the deployed adapter app can
be looked up after it stops, with matching tags and stdout. No checkpoint
export was started by this probe. The candidate Site now exposes a separate
owner-bound checkpoint-export write action and recovers an existing sender via
training status. The feature remains disabled by default; applying the required
D1 migrations, deploying the compatible adapter and verifying the actual
private upload remain outstanding. Independent security review is incomplete.

The candidate now also requires an unexpired, explicitly configured hourly
quote for the export Sandbox's fixed 1 CPU / 2 GiB tuple. Its reservation must
cover the entire 300-second deadline. A stale quote blocks a new start, while
an already-sent export can still be inspected. This is a configured estimate,
not a provider billing cap; separate control-function fees may also apply.

The sender's candidate hard memory limit was later raised to 4 GiB because an
allowed 1 GiB checkpoint can exist both as the source file and as the
downloaded verification copy in tmpfs. The configured quote must cover the
new 1 CPU / 4 GiB tuple in `OWNER_KAGGLE_EXPORT_4G_HOURLY_MICROUSD` before this
disabled feature can be enabled; a quote under the former key is not reused. Actual
1 GiB round-trip behavior and its full cost remain unverified.

### Private Hub transfer diagnostic

A CPU-only fixed-domain Sandbox test timed out during a 12 MiB private Hub
upload; the exact destination was not present after the Sandbox stopped. A
separate diagnostic with `HF_XET_CLIENT_LEGACY_DIRECT_XORB_UPLOAD=1` reached
the readback stage, but timed out during download. A read-only Sandbox with
the Hugging Face documented CDN and Xet hostnames then retrieved that exact
private diagnostic file at an immutable revision: 12,582,912 bytes, SHA-256
`c8aa53a0ea8ebe055b5f3d8bbe017a525e189fdf962c43074ab6a4937eea51e5`.
The upload diagnostic did not save its original hash, so this is not an
independent source-to-destination checksum match or a checkpoint export.
The diagnostic file remains in the private artifact repository. Both Sandboxes
terminated; exact individual charges were not established. No GPU ran.

The candidate sender now uses that legacy-Xet setting and the documented
Hugging Face CDN/Xet hostnames, without granting general S3 access. See the
[Hugging Face Xet firewall guidance](https://huggingface.co/docs/hub/xet/using-xet-storage)
and [download hostname guidance](https://huggingface.co/docs/hub/main/models-downloading).
The candidate has not yet been deployed or tested on an actual checkpoint.

A final separate CPU-only diagnostic using the candidate Xet setting and the
expanded fixed hostname list uploaded a new random 12 MiB file to the same
private repository, downloaded it at the returned immutable revision and
matched the original SHA-256. The Sandbox reported terminal and the Modal app
completed. The second diagnostic file remains private in the repository. This
proves the tested transfer combination, not an actual Kaggle checkpoint export,
production deployment, exact cost, or GPU cleanup.

The deployed image's actual `HuggingFaceArtifactStore.publish` implementation
was also exercised in an isolated CPU-only Sandbox with the same restricted
network settings. A separate 12 MiB diagnostic file was written to the private
repository and independently re-downloaded and SHA-256 matched at the returned
immutable revision; the Sandbox was terminal. This additional private
diagnostic file remains in the repository. The Kaggle-to-Hub orchestration,
production candidate, provider cleanup and exact charge are still unverified.

The Site candidate also restores an in-flight sender from its durable,
owner-bound checkpoint claim after the underlying training result changes.
An ambiguous transfer no longer prevents independent training-status and
cleanup reconciliation. Offline tests cover a lost send response, prevention
of a second send, and export completion after the training run is terminal;
these are not a live provider recovery test.

### 2026-12-15: exact candidate Kaggle readiness

A temporary CPU-only Modal app loaded the 89-file snapshot of candidate commit
`3cad56143c55b36187e3acb08f30066b9797254a` and invoked its real Kaggle
readiness dispatcher with the fixed Sandbox readback enabled. The provider
reported sufficient current GPU quota, the expected personal namespace and a
verified short-lived control credential. Dataset/kernel sender, verifier and
output-reader readiness were configuration checks only; the individual
fine-grained dataset and kernel scopes were not verified. No Kaggle job or GPU
was started. The temporary app completed. This does not prove dataset upload,
kernel submission, checkpoint recovery, actual GPU allocation or provider
cleanup, and the temporary image is not the production adapter image.

The same committed adapter code was then exercised in a temporary CPU app
against the earlier diagnostic kernel `6271e89fcc79ec2adb300f95f0c7ed66`.
The readiness and output dispatchers returned a private, binding-verified
partial output with the recorded 178,349,951-byte checkpoint descriptor and
`cleanup_pending`; GPU use remained `null`. The diagnostic assembled its own
test receipt, rather than reading an authenticated D1 record, so it does not
prove the ChatGPT-to-Sites lifecycle, independent checkpoint integrity or GPU
cleanup. No new Kaggle job was submitted, and the temporary app completed.

### 2026-12-15: ZeroGPU CPU isolation fixtures

The existing private `Unjuno/gpu-control-owner-eval` Space reported running on
ZeroGPU. Its fixed CPU-only filesystem fixture returned `enforced` for one
Landlock read restriction, and its fixed CPU-only socket fixture returned
`enforced` for one seccomp restriction. Each explicitly returned
`isolation_verified=false`. The client observed 300 seconds of available quota
at that time; quota is not a future allocation guarantee. No GPU or repository
code ran. These narrow fixtures do not establish that credentials, inherited
file descriptors, process access, all network paths or GPU resources are
isolated; owner-selected Hugging Face execution remains disabled. The temporary
Modal client apps completed; their exact costs were not measured.

### 2026-12-15: RunPod pool recheck

A read-only request using the existing management-read credential observed the
candidate endpoint in pool `AMPERE_24`. The catalog listed four members at
$0.75/hour and the endpoint excluded three, leaving L4 among the listed
members at observation time. This is an exclusion policy, not proof that the
provider cannot later add another member or allocate a different GPU. RunPod's
[failure billing guidance](https://www.runpod.io/blog/failed-requests-real-charges-how-runpod-serverless-billing-works-when-workers-fail)
also says provider retries, startup and idle time can be billed. This read did
not submit a job, verify a per-run billing cap, or prove cleanup. The temporary
Modal client completed; its exact cost was not measured. Do not treat the
catalog snapshot or an execution timeout as a provider-enforced cost ceiling.

### 2026-12-15: OAuth privacy and CI trust remediation

The Daybreak scan of PR #116 reported a trusted-publisher exposure on the
private `Unjuno/gpu-control-owner-eval` Space. The unneeded diagnostic workflow
was removed from the PR branch. The Space settings were independently checked
in the owner's signed-in browser: the publisher trusted that branch and
workflow with read-only repository access. The specific publisher was removed;
the settings page subsequently reported no configured trusted publishers. The
Space and its files were not removed. This addresses the observed trust binding;
it is not a new independent security scan of the amended PR.

Sites version 126 restricts external OAuth access to experiment history and
artifact reads to the separately consented `account:private_read` scope. Native
Sites owner access remains available; an authenticated existing-run listing
succeeded after publication. Legacy external OAuth grants require renewed
consent for these reads. A full external-client reconnection was not exercised.
No GPU job was launched during these checks.
