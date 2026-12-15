# Owner-selected experiments on free GPU providers

Status: design in progress; neither provider accepts owner-selected source yet.
The existing Modal owner-training route and fixed Orbitune routes remain unchanged.

## Candidate Kaggle runtime packages

Some Kaggle images already include large libraries such as PyTorch. An
owner-selected Kaggle manifest may opt in to checking exact versions of those
provider-managed packages instead of bundling their wheels:

```json
"kaggle_runtime_packages": { "torch": "2.11.0+cu130" }
```

This is an example version, not a promise about the current Kaggle image. The
runner checks the requested versions in the interpreter that will run the
workload and stops before executing owner code if any version is unavailable or
different. The GPU runtime is provider-managed and unpinned: the version check
does not verify the package binary, its transitive dependencies, or the runtime
image hash. Other packages already installed in that image are also visible to
the workload. These facts are returned in the candidate plan and run status.
Downloaded packages still require an exact version and wheel SHA-256 in the
lock. An explicitly declared runtime package may also remain in that lock when
the versions match exactly; staging omits only its wheel and the GPU worker
checks the installed version before running code. The original lock remains
unchanged and bound to the source commit. This version check does not verify
the runtime package's binary against the lock's wheel hashes. If no extra wheels are
needed, the required lock file can contain only a comment. This option is not
accepted for Modal or Hugging Face execution. Kaggle admission remains closed
until the complete route and actual provider runtime are independently tested.
The agent may alternatively supply `kaggle_runtime_package_names` to Kaggle
preview/prepare. The server takes the exact versions from the pinned lock and
binds both names and versions to the plan; no repository modification is
needed. The stage and generated kernel independently recompute the selection
from that lock, and the worker checks installed versions before owner code.
The agent must disclose that provider-managed binaries are not hash verified;
this is an explicit selection, not automatic replacement. The installed
versions and image compatibility remain unknown until provider execution.
The staging worker first resolves the exact compatible, hash-locked wheels and
checks their combined declared size before downloading any wheel. An oversized
lock therefore fails before wheel transfer, but still incurs any source staging
and index lookup costs. Provider-managed runtime packages are an explicit
manifest choice, never an automatic replacement for a pinned dependency.

## Objective and contract

An authenticated owner selects an installed GitHub repository and immutable
commit. The existing source contract verifies `.gpu-control/experiment.json`,
the hash-locked dependencies, entrypoint, task and declared outputs. The agent
chooses a requested provider or presents an available free option; it does not
silently fall back to a paid provider. Persist the selected provider, source and
bundle digests, provider version, budget, result and cleanup under the owner's
run identity. An uncertain submit is reconciled, never repeated blindly.

For a repository without this contract, preview/prepare also accepts an
explicit `experiment_manifest` and `dependency_lock_text`. The manifest uses
`.gpu-control/generated-requirements.lock` as its lock path. Both inputs are
validated, hashed and included in the owner-bound plan. Trusted staging adds
them only to the private run snapshot, refuses collisions with repository files,
and does not modify or commit the source repository. The generated kernel
verifies the same hashes before running. The agent must obtain a real entrypoint
and exact dependency hashes; it must not invent them or treat this as proof that
the repository implements the requested experiment. This is source-level
candidate behavior, not proof of a deployed or live provider route.
An optional manifest `arguments` array supplies up to 16 bounded literal argv
items to the selected Python entrypoint, without a shell. Exact `{output_dir}`
and `{input_checkpoint}` items resolve to the current run's private paths;
the latter is rejected when no input checkpoint was bound. Modal and legacy
Colab paths reject the new field rather than silently ignore arguments.
An optional `pythonpath` list names at most four existing directories within
the verified source snapshot, such as `src`; no absolute or parent paths are
accepted. This explicitly changes Python import lookup for owner code, and
does not install the repository or execute a shell.

## Provider boundaries

* Kaggle: stage a bounded snapshot from the verified commit, without GitHub or
  provider credentials injected into the submitted code. The snapshot can
  still contain sensitive files already committed to the source repository;
  protect its transport, provider visibility, retention, and deletion. A private
  Kaggle dataset can carry the source and locked wheels into an offline
  kernel, but its creation, exact version, visibility, licensing metadata,
  retention, and recovery after an interrupted upload need verified handling.
  Do not silently apply a public license or delete a dataset whose ownership
  and run association are not established. Submit a private GPU kernel
  with networking disabled, after confirming included quota. Track its exact
  version and report cancellation unsupported where the provider has no
  reliable cancellation API. Depend on no automatic paid fallback.
* Hugging Face: the current private Orbitune Space carries an artifact token
  and executes a fixed evaluator. Arbitrary source must never run in that same
  credential-bearing process. A separate owner-only short-lived execution
  boundary must first prove that workload code cannot read Space/provider or
  other users' credentials, inspect other requests, or change service files.
  ZeroGPU is a bounded Space function, not a general long-running job runner;
  quota and eligible runtime must be checked per run. As of 2026-12-12,
  [ZeroGPU pricing](https://huggingface.co/docs/hub/spaces-zerogpu) says that
  eligible paid tiers can consume prepaid credits after included quota. A $0
  plan reservation is not evidence of a provider-enforced spending stop. The
  free-only route must establish a current provider-side boundary before any
  execution, or remain closed. If such isolation or
  free-only quota enforcement cannot be established, report the precise
  blocker rather than advertise generic execution. Hugging Face documents that
  the GPU worker is forked from the Space process and that multiprocessing
  pools cannot be used inside the GPU function. A fork alone therefore does
  not prove secret or request isolation; any proposed boundary must be tested
  against the actual provider process and credential model.

References: [Kaggle kernel metadata](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels_metadata.md),
[Kaggle datasets](https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets.md),
[Hugging Face ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu), and
[Hugging Face ZeroGPU process model](https://github.com/huggingface/skills/blob/main/skills/huggingface-spaces/references/zerogpu.md).

Private GitHub source and outputs must remain private when copied to a provider.
Provider authentication is confined to trusted staging/control components;
workloads receive neither installation tokens nor reusable provider secrets.
The source snapshot must be commit-bound, size-bounded, contain no links or
special files, and be materialized without executing repository instructions.
Do not write plaintext source into public metadata or logs. Downloaded wheels
must be hash-verified and compatible with the provider runtime. The explicit
Kaggle runtime-package option above is version-checked but not hash-pinned. No
networked workload installation or arbitrary shell interface is implied.

## Delivery order

1. Add provider-neutral bounded source snapshot and integrity tests, reusing
   the existing verified Git staging operation.
2. Implement Kaggle private bundle staging, exact-version dispatch and durable
   recovery with quota checks. Test offline, including failure and duplication.
3. Prove the separate ZeroGPU credential/workload boundary and quota semantics
   before exposing the owner-selected Hugging Face route. Implement bounded
   evaluation and preserve artifact identity and cleanup independently.
4. Extend existing MCP registration/preview/submit and run history contracts;
   preserve existing fixed routes and Modal behavior. Do not claim capability
   until the corresponding provider route is deployed and verified.
5. Review security and test end-to-end under the user's current spending and
   authorization limits. Distinguish local mocks from real provider outcomes.

## Integration status

The candidate includes default-off Sites and adapter release gates for the
Kaggle sender. Their presence alone is not proof of provider readiness and
must not be enabled while the repository is parked without the applicable
reviewed policy change and release gates. When enabled, a saved plan exposes
submit preflight; submit still checks the exact owner-bound plan, quota,
personal token scopes, stage image, sender/readback configuration, and shared
Modal staging reservation. GPU quota does not cover Modal control calls,
storage, or egress. Existing production flags and credentials are unchanged.
If release is withdrawn after Sites records a send intent, the candidate
adapter atomically records a ticket tombstone before returning pre-create
rejection. That tombstone excludes another sender using the same ticket and
can be recovered after a lost response. Migration 0059 records this exact
sender as not created. It does not confirm cleanup of the earlier stage,
Dataset or GPU, or release the reserved budget; those still require separate
reconciliation. Older adapters without the tombstone leave the outcome
uncertain and never authorize another send.

The offline Hugging Face input assembler and verifier can carry an optional
checkpoint (up to 1 GiB) alongside the pinned source and locked wheels. They
stream and compare its size and SHA-256 before exposing the input directory.
The caller must bind that descriptor to the authenticated owner's saved run,
provide quota-limited private scratch and a hard deadline, and establish the
workload isolation described above. A digest match does not prove that a model
file is safe to deserialize. This helper is not connected to a Space, a live
provider call, or MCP, and does not establish current quota or costs.
The non-executable Hugging Face preview/prepare candidate can also bind an
optional checkpoint from an owner's saved Modal or Kaggle run. The source plan
fingerprint, fixed commit, size and digest are persisted in the evaluation plan.
Modal checkpoints require confirmed cleanup. When early Kaggle output reads
are configured, a successful Kaggle result may be bound with cleanup still
unknown, only after resolving its exact owner-bound Dataset and kernel claims;
the plan explicitly records the cleanup state. A Kaggle result whose GPU
use is unverified keeps that distinction. This is plan binding only: the
checkpoint transfer and actual ZeroGPU execution remain unconnected.
An owner-bound exact-plan submit can optionally query the adapter's signed,
read-only quota observation when both Sites `OWNER_HF_QUOTA_PREFLIGHT_ENABLED`
and adapter `OWNER_HF_QUOTA_READ_ENABLED` are explicitly enabled. Both default
off. The read uses a separate HF workspace limit of five calls per 24-hour
window and a 60-second cooldown, so it cannot consume Kaggle status slots.
This is a call limit, not a dollar cap; adapter control-function charges can
still apply. The adapter also requires a configured
`OWNER_HF_EXPECTED_ACCOUNT` and checks the read token identity against it before
reading quota. This configuration match is not proof of linkage to the Sites
owner. The result is only a point-in-time observation,
not a provider cost cap, execution authorization, isolation proof, or guarantee
against concurrent usage. A prepared HF draft still does not advertise submit,
and no HF execution is enabled by these flags. A matching authenticated token
with billing-read permission and a live verification remain necessary.
An offline adapter helper can now read a Modal checkpoint from the fixed
run-owned Volume path using a signed-channel caller's saved terminal receipt,
then stream it into the evaluation input while checking the entire digest.
It neither authenticates that caller by itself nor dispatches a Space. A
separate offline helper can also reassemble a Kaggle checkpoint from bound
private pages, reserve a call budget before each page, and compare its full
digest before packaging. Its caller must provide the authenticated read-only
worker, durable budget, private scratch quota and a hard deadline. Neither
transfer is wired to a live Space; a provider-enforced ZeroGPU isolation
boundary remains unimplemented.

The local evaluation worker composes this verified input with the existing
locked-dependency runner. When a checkpoint is present, the evaluation
process receives its verified private path as `GPU_CONTROL_INPUT_CHECKPOINT`;
`GPU_CONTROL_CHECKPOINT_DIR` remains the separate writable output directory.
For this Kaggle/HF candidate, a declared `checkpoint/<relative-file>` or
`checkpoints/<relative-file>` maps to that file inside the output directory.
When the usual `checkpoint.pt` is absent, exactly one present declared file
is linked to `checkpoint.pt` for the existing readback contract. Multiple
present candidates fail instead of being guessed; symlinked paths are refused.
If `checkpoint.pt` and a different declared checkpoint both exist, collection
fails as ambiguous rather than choosing one.
Input verification, offline installation and execution share the plan's
runtime deadline. Cooperative checks cannot interrupt a blocked system call,
so the isolated caller must still enforce an independent hard deadline.
An offline result verifier also parses a bounded evaluation report, rehashes
the declared metrics, checkpoint and artifacts, and leaves GPU usage and
cleanup unverified. The authenticated owner/run binding and private result
transport remain the caller's responsibility; this verifier is not deployed.
The local worker can compose execution and verification into a receipt with
the owner, run, plan fingerprint, source commit and report hash. The worker
checks the owner and fingerprint against the exact saved plan JSON and checks
the supplied plan contents before execution. The caller must still authenticate
the request and bind the saved plan to the run ID; the receipt is not a
provider-signed attestation and requires an authenticated transport.
An internal Sites context loader binds an existing dispatched run to its exact
owner, persisted plan fingerprint and consumed matching authorization. It is
read-only and cannot dispatch. Current non-executable HF drafts lack required
runtime and authorization fields, so this loader does not enable them.
The candidate Sites status handler can validate an authenticated adapter's
bound evaluation receipt and persist the result with GPU use and cleanup
unknown. `OWNER_HF_RESULT_READ_ENABLED` defaults off and must remain off until
the isolated provider transport, exact-run reconciliation, cost controls and
release gates are implemented and verified. No HF dispatch is added by this
read path; it must never be used as proof of provider cleanup.
The caller must provide an isolated worker and private bounded storage. This
source-level composition does not isolate a Space process, establish GPU use,
enforce quota, or make the Hugging Face route executable.

The branch includes local-only source bundle, safe extraction, run-scoped
Kaggle metadata, mounted input digest verification and a source runner. They
are not imported by the deployed adapter and do not make either new route
available. The runner deliberately requires a separately isolated worker and
does not establish a network, process, GPU or secret boundary itself.

The branch can also generate a private offline Kaggle script containing its
worker modules and plan-bound input digests. A local CPU test executes that
generated script against an isolated fixture and checks its checkpoint,
metrics and declared artifact hashes. Missing metrics or invalid declared
artifacts fail the result; a valid checkpoint's identity is retained on output
failure. These local records are not yet copied into the central run ledger. The
existing owner-training receipt flow now also allows a bounded checkpoint from
selected output-validation failures, after owner/plan binding and confirmed
cleanup. Chunked reads remain unverified until the assembled SHA-256 matches.
This extends the existing Modal route; it does not itself connect Kaggle reads.
The generated kernel reserves the smaller of 60 seconds or one third of its
approved session limit for output hashing and collection. Bootstrap and input
verification share the remaining budget with the workload; the plan reports
that maximum before submission. Setup failures produce a sanitized terminal
report without claiming GPU use. This reserve is not a guarantee: provider
startup, blocked system calls, large outputs or a provider-enforced timeout may
still prevent the result file or partial checkpoint from being returned. Before collecting
outputs, the provider must also establish that no workload process can keep
modifying paths. Failure-output retention on Kaggle is not yet verified. The
result marks GPU usage as unverified: a successful process is not evidence of
GPU use. Kaggle mount layout, Python dependencies, provider-enforced limits,
network isolation, secret isolation and live output recovery remain unproven.
The staged script recognizes the slug, owner/slug and datasets/owner/slug
mount layouts. Missing, ambiguous or symlinked candidates fail closed, and
source and wheel hashes are still checked before execution. The layouts are
covered by local fixture tests, not a live Kaggle run; see Kaggle's
[mount-path documentation](https://github.com/Kaggle/kaggle-cli/blob/main/docs/benchmarks.md).
The script reads modules from its enclosing provider image, which must be built
from the reviewed immutable commit before any submission is enabled.
An assembly helper now connects the existing stage binding to the dataset and
kernel files, and removes incomplete local output on a mismatch. Its caller
must establish owner authorization and plan authenticity first; the helper
does not verify either, upload inputs, or submit a job.
There is also an unconnected, one-shot dataset uploader with mocked tests. It
requires a genuinely durable atomic claim store that outlives the dataset, a
credential-bound Kaggle owner and a control worker isolated from workloads.
It uploads a fresh private snapshot of verified files and treats uncertain
responses as uncertain instead of retrying. None of these prerequisites or
Kaggle's private-upload behavior has been established in a live run yet.
The draft one-shot kernel push helper is also unconnected. Kaggle's
existence-check and push are separate operations: a conflicting writer can
create the slug between them, and detecting version 2 happens after the push.
Similarly the dataset reference in kernel metadata is a mutable slug, not a
verified immutable version. Mounted content hashes prevent execution of
different bytes, but they do not prove that no GPU was allocated or that the
dataset stayed private. These gaps must be resolved or explicitly enforced by
the deployment boundary before a live route is enabled.
An append-only D1 migration and draft claim functions now model one-time
dataset and kernel operations with owner/plan binding, cancellation checks,
and a dataset-version dependency. A draft dispatcher compares verified input
and runner hashes against its bound resource descriptor; archive and kernel
verification currently use injected download/status callbacks. A local
composition test exercises upload, provider readback and recovery with fake
callbacks. Readback helpers now construct the official Kaggle SDK calls with
explicit versions. An offline contract test also runs the pinned Kaggle 2.2.5
SDK's request construction with a fake transport and verifies that both status
and pull send `version_label=v1`, and that dataset downloads carry the specified
version number; this guards against the earlier SDK bug in
[Kaggle issue 1200](https://github.com/Kaggle/kaggle-cli/issues/1200). It does
not verify real provider behavior or account access. These pieces
are not wired to live provider calls or deployed.
The additional forward migration stores canonical, digest-bound descriptors so
the owner/run binding can be restored after a worker restart. Existing claims
without a descriptor remain fenced and cannot be upgraded into a new send;
they require separate read-only reconciliation. Deployment must avoid mixing
old and new writers and must verify any unresolved claims before enabling this
route. Neither experimental migration has been applied to production.
An experimental fixed readback subprocess strips unrelated credentials and
uses process and file limits plus a parent watchdog. A per-run disposable
filesystem with a total quota is still required, including if its parent is
terminated; cooperative deadlines alone cannot bound blocking provider calls.
A cancellation can arrive after the send fence and before the
provider call; status, cancellation and cleanup must reconcile that race.

Explicit provider arguments in the training preview/prepare contract return
`OWNER_SELECTED_PROVIDER_NOT_READY` for Kaggle and Hugging Face until their
end-to-end routes exist. The existing provider capability entries describe
their fixed routes as `registered_workload_only`; specifying an unavailable
free provider must not silently produce a Modal plan. Existing clients that
omit the provider retain the current Modal behavior, so client instructions
and independent ChatGPT acceptance must still verify correct selection.
When the chosen commit lacks an experiment manifest, inspection and free-plan
preview can list up to five other branch heads whose immutable commits contain
valid source contracts. The selected commit is not changed, branch data is
untrusted, and a compatible manifest is not proof that its code implements the
user's requested experiment. Failed or truncated searches are marked limited;
registering and validating the appropriate commit remains necessary.

Before connecting a Kaggle worker, verify that the configured Kaggle account
owns the run-specific private dataset, bind the approved expected digest to
the actual mounted bytes, and verify the provider-enforced network/private
settings. Package the full locked wheelhouse using an independently bounded
private route; install only with hash checks and no network. Persist a durable
single-submit identity before dataset/kernel creation and reconcile ambiguous
responses without another push. Store the exact dataset/kernel version and
return bounded metrics/checkpoints with independent integrity checks.

The Hugging Face MCP connector observed on 2026-12-11 was authenticated as a
different account with read-only repository scope; the owner's existing
`Unjuno` Space was accessible in the signed-in browser. That Space is private
and has a read token, so it must not be reused as an arbitrary-code worker.
Do not infer future connector permissions or the availability of another
ZeroGPU Space from that observation; recheck before a provider write.

On 2026-12-11, a separate owner-controlled private ZeroGPU Space with no
configured Space secrets ran the diagnostic in
`examples/huggingface_zero_gpu_diagnostic.py` through its UI. It reported a
real NVIDIA RTX PRO 6000 Blackwell MIG GPU, performed a 512-square matrix
multiplication and returned checksum 134217728. This is live evidence for that
diagnostic only: it does not demonstrate GPU Control integration, arbitrary
repository evaluation, network isolation, secret isolation for general code,
artifact retrieval, or future quota and billing conditions. The Space remains
private and can sleep; no user repository or checkpoint was loaded for this
test.

A second diagnostic in the same private Space launched a clean-environment
Python child under `@spaces.GPU`. The child performed the same GPU matrix
operation and returned the same checksum and GPU model. The matching example
is `examples/huggingface_zero_gpu_subprocess_diagnostic.py`. This establishes
that this short subprocess pattern worked once; an environment-filtered
subprocess is not an OS sandbox and does not prove secret or network isolation.
A CPU-only attempt in that Space to create a user and network namespace with
`unshare --user --map-root-user --net` returned exit code 1 with an
`Operation not permitted` classification. This rules out
that attempted mechanism in that observed runtime, not every possible
isolation technique or future provider configuration.
The CPU-only `examples/huggingface_zero_gpu_isolation_probe.py` can query
whether the kernel exposes a Landlock ABI without loading private data or
starting a GPU. A positive result is only feature availability: Landlock's
filesystem and network restrictions vary by ABI and do not by themselves prove
process, credential, file-descriptor or GPU isolation. On 2026-12-15 the
existing private owner Space returned `enforced` for that fixed CPU-only dummy
filesystem read fixture, and separately returned `enforced` for the fixed
socket-syscall fixture. Both responses explicitly reported
`isolation_verified=false`; neither test ran user code or used a GPU. The
tests do not establish coverage of other syscalls, inherited descriptors,
process attacks, secrets, networking, or GPU isolation, and do not enable the
owner-selected execution route. See the [Linux Landlock documentation](https://docs.kernel.org/userspace-api/landlock.html).
Separate unauthenticated GETs to the Space's Hub landing page and app root
returned 401 and 404 respectively. This does not establish authorization for
every API, queue, websocket or replay path. Standard Spaces permit outbound
HTTP/HTTPS, so a filtered child environment alone must not be treated as
isolation for private source, credentials or other users' experiments.

An owner-Kaggle output verifier recomputes the hashes of downloaded
checkpoints, metrics and declared artifacts rather than accepting the
workload's manifest as proof. Local tests exercise both the generated CPU
fixture and modified or malformed output. A completed result with no independent
GPU evidence remains `completed_gpu_unverified`, not a GPU success. This
verifier is not yet connected to a deployed provider download or the central ledger;
its caller must authenticate and bind the exact provider version, confirm
terminal state, isolate the download, exclude concurrent writers and confirm
cleanup. It does not establish those properties on its own.

A draft exact-version output reader now composes the authenticated Kaggle SDK
listing, a bounded allowlisted download and this verifier. It reads only the
result, checkpoint, metrics and declared artifacts and checks private terminal
identity before and after retrieval. It currently accepts signed download URLs
only on `storage.googleapis.com` without redirects; whether real Kaggle output
uses that host and the expected file layout remains unverified. It requires a
disposable, quota-limited worker and hard process deadline, and is not yet
wired into the deployed adapter or central ledger. The draft readback process
now verifies the exact runner before fetching outputs and returns only verified
metadata; it deletes temporary file bytes on exit. Durable private checkpoint
and artifact storage or a bounded re-download path is still required before the
user can retrieve their contents. A draft range reader and isolated subprocess
now implement bounded re-download against a previously verified descriptor;
the caller must obtain that descriptor from the owner's immutable, cleanup-
confirmed run record. The full assembled file must match the stored SHA-256.
The draft Sites implementation resolves its descriptor from D1 and routes
the existing checkpoint and artifact tools through a bound delegate. The
candidate provider adapter dispatches these calls to the Kaggle reader under
default-off release gates; this has been tested offline, not deployed or
verified against the live provider. Actual provider support for the required
range response remains untested. Owner-selected Hugging Face artifact requests
are explicitly rejected until their own bound reader exists; they never fall
through to the Modal training reader.
