# Owner-selected source preflight: Kaggle candidate

This is source and packaging evidence, not a GPU execution or release acceptance.
It uses `Unjuno/model-as-a-paper` at commit
`201099cb37708949cc0531872ede272ab519e70d` as an example of a user-owned
repository. It does not make the feature specific to this repository.

On 2026-12-11, the candidate `inspectOwnerFreePlan` checked the committed
`scripts/gpu_control_smoke.py` using the real GitHub Contents API. An explicit
private overlay selected Python 3.13 and provider-managed `torch==2.11.0+cu130`;
the candidate source checks passed and the entrypoint was present, without
confirming its file type or the provider runtime. Execution remained blocked
with `OWNER_SELECTED_PROVIDER_NOT_READY` and quota unverified.

The candidate `build_owner_source_bundle` then packaged the same actual Git
commit and overlay locally. It included the entrypoint and
`src/model_as_a_paper/model.py`, and the bundled manifest matched the overlay.
The staged source was 657,793 bytes and the archive 669,428 bytes. The GitHub
repository was not modified and no GPU or provider job was started.

The selected entrypoint is a ten-step **synthetic integration check**, not a
scientific training run. The requested Python and Torch versions are a
candidate configuration: current Kaggle runtime compatibility, free quota,
GPU allocation and package binaries remain unverified. Kaggle's provider
image and managed packages are not hash-pinned by this plan.

On 2026-12-12 the published Site still reported version 119 and an active MCP
connection. Its database overview listed the existing training tables but no
owner Kaggle provider-claim or export tables; the new candidate migrations
therefore cannot be assumed deployed. Its production environment did not list
the candidate `OWNER_KAGGLE` or `OWNER_HF` settings. The local Hugging Face
CLI identity was authenticated, but could not read the existing private Space
with its current token. This does not determine the separate server token's
permissions. The approved Space contract remains the fixed Orbitune endpoint,
not an owner-selected code executor.
The candidate also treats an absent Space journal as unknown rather than a
confirmed failure or cancellation. For compatibility with the currently
pinned older Space, status-only `failed` and `cancelled` responses remain
ambiguous; a failure directly returned by the evaluation endpoint is retained.
The adapter reports cancellation unsupported because this Space cannot stop a
running GPU call. These changes are source-only until the adapter is deployed;
the new Space behavior also requires a separately deployed and pinned revision.
The candidate now returns a sanitized `PROVIDER_STATE_UNCERTAIN` response for
a known handle with an ambiguous Space state, rather than a generic adapter
error. Sites does not overwrite the last saved provider evidence with that
response and offers only status reconciliation, never a replacement submit.

An earlier production Modal integration run for this commit recorded a
178,349,951-byte checkpoint. The existing ordinary Kaggle output readback is
bounded to 64 MiB, so this observation exposes a material remaining gap:
the full checkpoint cannot yet be claimed recoverable or independently
verified through the normal Kaggle output route. A cached large-output path
remains disabled until its lifecycle and cost controls are enforced. Research
training may also need an explicitly supplied dataset; the current candidate
only attaches the per-run source Dataset and does not make a separate corpus
available automatically.

The candidate now contains an internal checkpoint export primitive that reads
the exact private Kaggle output into bounded temporary storage, checks its full
size and SHA-256, and invokes the existing private Hub store, which verifies an
immutable revision by downloading it again. This primitive is not wired into
MCP, has not been exercised against a live provider, and is not a release of the
large-checkpoint path. The caller still needs owner/plan-bound authorization,
durable one-shot, a confirmed-stopped sender before read-only recovery,
enforced scratch/deadline and cost limits, credentials isolated from user code,
and cleanup evidence. The private Hub store has a tested read-only recovery
primitive that checks the full existing file at an immutable private revision;
it must not be used to infer that a missing file means a prior sender stopped.
The candidate also has a non-routed D1 claim prototype that reserves a bounded
amount in the shared Modal compute ledger and fences duplicate sends. It does
not yet launch, reconcile, release a Sandbox, or cap provider control-function,
network, Hub or storage charges; the migration and claim must not be treated as
an enabled export route. An unsent claim can move to the next month only after
the new period's budget is reserved; a claim already marked sending never rolls
over or sends again automatically.
The candidate records a single sender's identity and stop evidence before it
persists a matching verified private Hub receipt. These primitives are not
routed: an authenticated adapter must independently establish the sender ID
and its stopped state. A missing or unknown sender stays uncertain. Stopping
the export sender does not establish GPU usage or whole-run cleanup.
An internal worker flow now validates the signed-request fields against the
owner, fixed destination and exact plan, checks the private Kaggle kernel's
runner and metadata, and only then streams the checkpoint to the private Hub
store. A local fake-provider test exercises this chain and rejects a changed
runner. HMAC authentication, a one-shot grant, enforceable runtime and scratch
limits, and actual adapter/MCP routing remain required before any live use.

An unrouted sender-inspection primitive defines a deterministic Sandbox name
and binds tags to the owner digest, run, plan and export binding. A trusted
deployment must use the same name and tags at creation and look up the exact
app/environment with terminated Sandboxes included. A missing name, changed
tags, ID mismatch or provider error remains uncertain. The installed Modal
1.6.4 SDK exposes the required `from_name(..., include_terminated=True)` and
`poll()` methods, but this has not been verified against a live Sandbox.

An offline orchestration prototype now joins the claim, one-shot send,
sender inspection and verified receipt persistence. A simulated lost response
recovers the original sender without another send; saved receipts remain
readable after the transient provider observation disappears. Adapter
responses are checked against the owner, run, plan and export binding. This
still has no production adapter, endpoint or live provider verification, and
the authenticated adapter, isolated credentials and enforced resource limits
above remain prerequisites.

A private-Hub checkpoint exported by this candidate can also be assembled as
an owner-selected Hugging Face evaluation input without the per-page Kaggle
readback limit. The assembly rechecks the owner-bound source and evaluation
plans, the exact private Hub revision, full size and SHA-256. Local tests use
fake provider responses and do not establish a deployed export, an isolated
ZeroGPU executor, a bounded live download, or a successful evaluation.
The checkpoint-read helper requires a separate artifact-read credential and
does not fall back to the write or Space credential. No read credential has
been provisioned by this change. A Linux-only parent watchdog terminates its
fixed download child on deadline; a local network-disabled Linux container test
checked normal completion, a hung child and private-revision rejection using
fake Hub responses. Provider I/O and the Modal runtime have not been tested.
The child has a per-file limit, not a total scratch quota. A disposable worker
scope, total scratch quota and concurrency ceiling remain required before the
helper is routed. The checkpoint is streamed directly to one bounded file
instead of creating a Hub cache copy. It still coexists with the evaluation
input archive. Modal documents a default 512 GiB
container disk quota; this is not a suitably small application-level bound.
The assembly helper now rejects a configured scratch budget smaller than its
archive-plus-extracted-input worst case, caps ZIP writes, and holds a local scratch
lock until the returned archive closes. The lock coordinates only processes
sharing that filesystem; it is not a multi-container limit or an operating
system filesystem quota. Existing staged source/wheel storage and worker
overhead must also be covered by deployment-level resource controls.
An opt-in Sites candidate can resolve a completed, owner-bound verified export
as a checkpoint source for a saved Hugging Face evaluation plan, without
claiming that GPU execution or whole-run cleanup succeeded. The flag is off by
default, its export migrations are not applied to production by this change,
and evaluation submission and live export transport remain disconnected.
An unrouted context builder also reconstructs the evaluation authorization,
source plan, Kaggle runner receipt and immutable Hub reference from owned
saved rows. It rejects mismatched owners, fingerprints, commits and hashes.
It cannot submit a provider request or replace the missing isolated executor.
On 2026-12-11, the streaming primitive also downloaded a 540,217-byte public
Hugging Face test file from the provider CDN and verified its full SHA-256
against its immutable Hub metadata. This does not verify private credentials,
the Modal worker, checkpoint export, a GPU job or evaluation.
