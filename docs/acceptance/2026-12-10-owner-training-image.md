# Owner training runtime image: bounded CPU verification

This is evidence for one image candidate, not a production release or GPU acceptance.

- Image: `im-3TiKPPIZV4FkMGROkuNe9P`, Modal Workspace `unjuno`, Environment `main`.
- Runtime source commit: `579ea1e78ee05f7130fe18b45dc879071c951255`.
- Base: official Python OCI index `sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f`; builder version `2025.06`.
- Built with Modal SDK 1.5.5; Git installation was limited to 1 CPU, 1 GiB, and 180 seconds. Registry import, image storage, and control overhead are outside that individual step's limit.
- In an isolated network-blocked gVisor CPU Sandbox using Modal SDK 1.6.4: Python 3.12.14, x86_64, glibc 2.41, Git 2.47.3. All five trusted runtime file SHA-256 values matched the specified Git commit. The verification Sandbox terminated with exit code 0.
- An attempted smoke using SDK 1.5.5 failed before Sandbox creation because it does not accept `runtime`. One subsequent comparison used an incorrect manually transcribed expected hash; the final comparison obtained all expected hashes directly from the commit and passed.
- Billing summary immediately afterwards showed metered workspace cost $0.40 and billed cost $0.00 for the current cycle. Billing may be delayed; this is not an exact incremental image-build charge or a guarantee of future cost.

The image has not been configured in Sites or the deployed adapter. No GPU, source-staging transfer, owner-selected workload, private dataset mount, production admission, or ChatGPT-to-GPU acceptance was performed. Platform compatibility with the separately built staging image and real Volume cleanup remain unverified. The adapter must be deployed with `modal==1.6.4` or a separately reviewed compatible SDK.

## Provider adapter deployment

After the image-only check, provider adapter version `v36` was deployed to
`unjuno/main` from isolated committed source `97f2d6c7f91f9d217263303d4c9f5e8b99c6ef11`
using Modal SDK 1.6.4. The GitHub App connection, owner authorization,
capabilities, training list, and a historical MAP status were read successfully
through the existing MCP after deployment. The historical MAP result still has
cleanup state `unknown`.

At this observation, owner-selected execution was still disabled: the Sites
runtime profile was unconfigured, the adapter runtime profile and control-plane
identity were unconfigured, and admission was false. No GPU Sandbox was started.
The immediately observed Workspace billing summary remained $0.40 metered and
$0.00 billed; reporting may lag actual consumption.

## Unreleased cancellation and crash recovery work

A local, not-yet-deployed candidate serializes a run's status, submit and
cancel actions and records GPU start intent before allocation. Offline tests
exercise overlapping cancellation and a lost GPU-create response. A Modal CPU-only diagnostic found that an ASGI request's current function call
ID returned NotFound from FunctionCall.get both during and after the request.
A separate spawned function's ID matched current_function_call_id; a zero-time
poll timed out while it was running and returned its result afterwards, including
from a reconstructed FunctionCall. A third probe returned FunctionTimeoutError
both on timeout and after reconnecting. All diagnostic Apps subsequently showed
stopped and zero tasks. One initial ASGI probe failed at startup because App.run
was not protected by a main guard; no conclusion was drawn from that attempt.

The local candidate moves submit/status/cancel to a spawned worker, with encrypted
and authenticated short-lived inputs. Modal may retain the ciphertext; private
artifact chunks and training logs are not copied into spawned-function results.
Terminal results remain owner-bound in the existing run store. These changes
are not deployed. The candidate now gives each recovery guard an independently
identified holder and allows another recovery operation to reclaim a guard only
after that exact holder is terminal. Offline tests cover nested interrupted
recovery and competing callers; a separate ephemeral Modal Dict test covered
one nested recovery and confirmed the temporary Dict was closed. Recovery
fails closed at 64 nested interrupted guards, on legacy locks without holder
identity, and when Modal cannot prove holder termination. The pinned SDK treats
OutputExpiredError as no unfinished inputs; this is worker evidence, not proof
that an already-sent Sandbox create RPC or GPU cleanup completed.

Modal documents a seven-day inactive Dict-entry retention. The candidate records
a GPU-start attempt in the run record before issuing create and forbids new
GPU starts when recovering an expired journal. For completed owner runs, Sites
can send an authenticated, owner/run/fingerprint-bound receipt from D1 after
confirmed cleanup, allowing read-only checkpoint or artifact access after a
journal expires. Path components are opened without following symlinks. Tests
cover journal loss and owner binding offline; real seven-day expiry and Volume
reads remain unverified. Queue expiry, SDK/server terminal semantics, cleanup,
and production admission remain unverified. Owner-selected admission is disabled.

Declared training artifacts are read in bounded chunks without rehashing the
whole object for each chunk. The MCP response explicitly marks integrity
unverified until the receiver assembles the complete file and checks its
recorded SHA-256; a successful chunk response does not certify the file.
