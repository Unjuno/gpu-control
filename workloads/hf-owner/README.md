# Restricted tensor evaluation for ZeroGPU

The private Space can start with only the fixed CPU isolation check. Startup
registers the guarded ZeroGPU function even with no execution endpoint. A
running Space or a successful CPU probe is insufficient evidence of a GPU run.

The trusted GPU parent accepts framed numeric requests on two dedicated
pipes. It holds all device handles and accepts no Python object, model file,
serialized graph, arbitrary method name or user-selected device. Each evaluation
gets a fresh handle table. The child starts with an empty environment and
installs the Linux filesystem and syscall policies before reading its entrypoint.

A repository can implement an evaluation entrypoint using the bundled client.
A small example of unscaled self-attention follows.

```python
import struct
from tensor_client import matrix

x = matrix(2, 2, struct.pack('<4f', 1, 2, 3, 4))
attention = (x @ x.transpose()).softmax()
values = struct.unpack('<4f', (attention @ x).read())
```

Reserve standard input and output for the protocol. The host pre-creates
the declared output files under `GPU_CONTROL_CHECKPOINT_DIR`. Open these
paths for writing in place. No temporary files, renames or new directories
are allowed. The child may write only those inodes (at most 16, with up to
64 pre-created directories including the root). Its 64 MiB budget is split
equally across files, rounded down. Output validation still applies, including
the 8 KiB metrics limit. The client supports rank-two little-endian float32
matrices, matrix multiplication, transpose, addition and multiplication
(including row broadcast), GELU, SiLU, layer normalization and softmax.
Release handles explicitly. This API does not transparently run PyTorch
repositories, custom CUDA kernels, or arbitrary dependency installers.

Before deployment the caller must verify the exact source and manifest, use
private link-free staging with bounded storage, enforce CPU and memory limits
and an external hard deadline covering the entire GPU process, validate
outputs independently and bind them to the same owner and run. A synchronized
matrix product is evidence of a device operation only. It does not authenticate
model metrics or prove provider cleanup. Never use the test backend for a live
receipt. Do not enable paid fallback.

`verified_evaluation.evaluate_verified_input` is the trusted staging entry.
It reuses the Sites adapter's owner-plan binding, source bundle, checkpoint,
output and wheel verification helpers. Supply only a descriptor from an
authenticated stager. The caller must independently bind its digest to the
authorized run and require the current private Space revision. Only locked
zip-importable py3-none-any wheels are accepted. No pip installer runs in
the parent. A checkpoint is exposed as read-only bytes via
`GPU_CONTROL_INPUT_CHECKPOINT`. The child writes metrics in
`GPU_CONTROL_CHECKPOINT_DIR`. The receiver must verify the report against
the actual files. GPU-operation evidence remains separate from this report.
The evaluation helper has no public listener or credentials.

The private host calls `space_parent.receive_staged` after verifying quota,
isolation and the input descriptor. The host supplies the observed revision
independently of the request. A saved receipt is returned before staging.
The one-time Sites grant precedes scheduling. Only the staged paths, entry,
arguments and time limits cross the decorated ZeroGPU boundary. The parent
and worker require a shared private filesystem and monotonic clock. Verify
these assumptions in the deployed Space before enabling admission.
A timeout with no durable receipt stays unknown, even after local files
disappear. Reconcile the original run without issuing another GPU request.

### Private transfer contract

The Modal adapter uses `stage_transport.send_once` with an already approved
request and the seekable archive from `assemble_owner_hf_inputs`. It posts
only to the fixed private Space host. The 128 MiB total input limit applies
to source, locked wheels and any checkpoint together. An atomic send marker
survives a lost response. Read the original receipt for recovery. Never
delete a send marker or create another plan to retry an ambiguous request.

Mount `install_private_route` only inside the private host after deployment
review. The host context must supply a durable receipt journal, observed
revision, private scratch, monotonic deadline, and distinct 32-byte transport
and Sites claim keys. Enforce live quota, isolation, process time and scratch
limits outside the handler. Scratch must fit both the upload and verified
copy plus extraction. Private ingress must preserve Content-Length. Disable
body logging. The Space never receives the GitHub credential. Only a verified
receipt is mirrored into the adapter journal. A lost response before that
mirror still requires read-only Space reconciliation.

The offline test runs FastAPI in process. It replaces HTTPS, Sites grants
and the GPU scheduler. It cannot establish private ingress compatibility,
runtime isolation, provider cleanup or actual GPU availability.

### Read-only receipt recovery

Mount `owner_hf_recovery.install_receipt_route` with the same durable
Space journal and transport key as the evaluation route. This handler
accepts an authenticated lookup only. It has no claim key, plan upload,
GPU function or execution context. A response is bound to a fresh lookup
nonce. The adapter checks the original owner, run, fingerprint and commit
before persisting a recovered receipt. An empty journal leaves the run
unknown and never permits another send.

Recovery defaults off. Only the adapter API's separate owner Space secret
may supply `OWNER_HF_RECOVERY_ENABLED` and `OWNER_HF_TRANSPORT_KEY`
(32 bytes encoded as lowercase hex). Never put these into the shared
training environment. Keep the execution claim key on Sites and the
private Space. Enabling recovery does not enable execution.

### Adapter admission

The signed Sites request for `owner_hf_release` is routed separately from
Kaggle readiness. The adapter checks an operator-controlled deployment record
in its private journal, scoped to the exact Space revision, evaluator digest,
control-plane commit and owner. It expires within an hour. No chat tool can
create or renew it. The record must reflect independent evidence of review,
bounded scratch, private isolation, receipt recovery and cleanup, disabled
prepaid extension and zero additional charges including staging and control.
An observation of remaining quota alone cannot supply this evidence.
Checkpoint-dependent plans remain closed until the
owner-bound download path is connected to dispatch.

### Time-limited infrastructure checks for natural-language requests

For a reviewed deployment the trusted operator can supply the account
observations before a run ID exists. Use this only for a Python 3.12
`evaluate` plan with an explicit overlay, the exact no-wheel lock and
`metrics.json` as the sole output. The operator never approves model code
on the owner's behalf. The owner requests each run and the signed submit
still checks live quota, receiver, exact authorization, budget and lease.

1. Check the exact build, CI, security review, isolation probe, private
   Space revision, receipt channel and previous cleanup. Check the current
   HF balance, no paid extension, remaining quota, Modal included amount,
   limit, D1 commitments and control costs. Stop if any is unknown.
2. Supply a private reviewed JSON observation on stdin to
   `sites/gpu-control-sites/modal/review_owner_hf_capacity.py` from the
   trusted operator environment. Its input is the strict field set in
   `owner_hf_capacity.py` minus the three values calculated from the live
   Modal billing summary and rates. Use UTC seconds and integer microdollars.
   Bind the evidence digest to the checked deployment and account records.
   Never use repository-supplied fields, a chat message, or a test fixture.
3. The default dry run checks the workspace, live bill, costs, reservations
   and headroom. The observation must be at most five minutes old at issue.
   Use `--publish` only for the reviewed number of requests (1–5). One
   immutable window per build expires by the end of that UTC hour. It
   cannot authorize extra charges. Publication itself starts no experiment.
4. During an authenticated submit preflight the adapter consumes one slot
   and binds its original expiry and reserved amount to the exact owner,
   run and fingerprint. A slot stays consumed even after an interrupted
   preflight. Ordinary previews, result reads, and dispatch retries cannot
   allocate a slot. The adapter never overwrites an existing grant.

The private hourly observation has to be refreshed when it expires.
Neither changing a token nor sending a chat message renews it.
The optional preview allowance and mandatory submit allowance are separate.
Use `training_list` to recover an existing submission, never another submit.

### Optional interactive account checks

The alternative requiring a separate operator decision defaults to off.
Deployment, login and a past successful run cannot turn it on. An existing
hourly record always takes precedence, including when expired or exhausted.
An ordinary capabilities call reads only a hint from the adapter journal.
It never queries billing, opens an allocation, or confirms quota. Control
calls can still consume Modal credits.

For an explicitly approved deployment, the operator must review owner
identity, the adapter, the private Space, the current billing cycle, the
included Modal amount, workspace limits, outstanding commitments and disabled
auto-recharge on both accounts. Bind the review to that decision and to the
exact build. Retain at least $1 of headroom beyond outstanding commitments
and the full five-request control reserve. This safety margin does not grant
permission to spend. The operator command `review_interactive_hf.py` checks
the private input described by `owner_hf_review.py` on stdin. Run it first
without options. Only `--publish` installs a decision. It must be at most
five minutes old when published. It cannot extend beyond the current UTC
billing month, apply to another build, or be overwritten. At month end,
wait for the new UTC billing summary, repeat the account and safety checks
and explicitly publish a fresh review. The adapter build can remain pinned.
A missing decision keeps the lane closed. Earlier reviews and counters remain
intact, including legacy per-build records. No paid quota extension or new
user token is required for this step. Use `--stop ADAPTER_COMMIT` before
changing settings or revoking the decision. A stop applies to all months
for that build.
This prevents further grants and source sends without deleting history.
It does not terminate a job already sent.

Only the authenticated exact submit can request a fresh observation for a
standalone, wheel-free tensor evaluation of at most 30 seconds. For every
request verify the private receiver, remaining free quota, personal prepaid
mode, zero paid credit balance, Modal cycle, spend, rates and remaining
headroom. The Hub credit response does not prove auto-recharge is disabled.
Keep the separately reviewed account setting current. Never infer it from
a zero balance. Billing, identity or receiver uncertainty blocks the run.
The Hub SDK pinned in the adapter predates `get_credits`, so the reader uses
the same fixed personal billing endpoint with redirection disabled and a
bounded response. No purchase or payment operation is supported.

The per-plan proof lasts up to eight minutes and stops by the end of the UTC
hour. It retains the single-use reservation of $0.10 of included Modal credit,
zero additional charge cap, owner lease and one GPU claim. D1 limits mandatory
checks to five per rolling 24 hours. A second independent journal limit is
five per UTC day. No background task refreshes a decision or sends a job.
After an interrupted check retain its slot and recover the same run.

The adapter runs only the fixed source preparation script with a reduced
environment. It passes the GitHub installation credential on stdin to that
script and never to the Space. The script accepts up to 56 MiB of locked
wheels. Stage and send have separate durable markers. Inspect the existing
run if either operation loses its reply. A marker alone never proves GPU use.

### Direct delivery to Sites

After verifying files, the private parent sends the bounded receipt to
`/internal/hf/evaluation-receipt` before replying to the adapter. A domain-
separated MAC covers the timestamp and exact receipt bytes. Sites validates
the consumed authorization, owner, plan, Space revision, one-shot claim and
result schema before writing the existing training result in D1. Duplicate
identical delivery is allowed. Conflicting receipts are rejected.

If the Space loses its connection to Sites, the signed adapter response and
read-only recovery path remain available. If all copies are lost, state stays
unknown. A receipt alone cannot confirm cleanup or attribute all model
operations to the GPU. No persistent Space volume is provisioned by this path.

### ZeroGPU release evidence

The private host observes the return status of the pinned Spaces 0.52.1
SDK release call in the evaluation's own request context. The observer
forwards the original SDK call unchanged and records no arguments. Only a
single HTTP 200 followed by removal of the Space scratch directory permits
a separate signed release proof. Missing responses, 204, 404, repeated
releases, uncertain deletion and an SDK version change all fail closed.

The adapter forwards that proof only after its staging directory has also
been removed. Sites verifies the owner, run, fingerprint, revision, report
digest and synchronized operation counts against the existing one-use claim
and saved result. A matching proof sets the cleanup timestamp without changing
the metrics or claiming model-wide GPU use. Normal reads of saved results stay
local. If the adapter reply was lost, a single explicit cleanup reconciliation
can read the existing journal. The provider is never submitted again.
