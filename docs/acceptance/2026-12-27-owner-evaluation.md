# Owner evaluation progress on 2026-12-27

## Private Kaggle evaluation

Sites registered the fixed GitHub commit `7501ff7c9364e32ae47bb7e667c903fd3c2686c4`.
A separate evaluation selected `examples/owner_cuda_distances.py`. The two
earlier unresolved operations were never replayed. The private notebook
reported Version 1, T4 × 2 and successful execution in 11 seconds. The
program addresses device 0, submits native CUDA kernels and validates the
copied output on the host. It has no CPU substitute. The provider returned
exit 0 and recorded 500,000 launches over 65,536 rows.

The expected mean squared distance is the mean of `4*(i-1)^2` over
`i=0..255`, namely 85,854. The 69-byte metrics document reconstructed
from that value and the observed launch count has SHA-256
`4e6fba3363511784ae0d7aec2619c42e27a538c545f1f0f2bad4e5d66526d91b`,
matching the saved record. A normal ChatGPT thread followed the queued
run through the owner list and later recovered the same numbers without
a user-supplied identifier. The read used the saved result.

The source stage and both sender sandboxes stopped. The notebook state
is terminal. Its separate process-level SM sample was absent. The machine
type, numerical check and source support the CUDA execution, but are not
an independent per-process utilization measurement. Keep
`completed_gpu_unverified`, `gpu_used=null`, `cleanup_state=unknown`.
The dataset claim records creation as version 1. No separate exact
dataset-version receipt or resource-deletion receipt was available.
Do not release reservations, remove private data or start a replacement
on the strength of these observations.

## RunPod candidate

An empty queue coexisted with a throttled L4 worker. No job was sent
in this condition. The single-device worker now checks an exact physical
GPU name for each supported device before the owner process starts. The
operator must pin a single eligible device. Changes require a fresh
catalog check, immutable image and price pins, existing-balance evidence
and approval of the resulting exact plan.

[Publication](https://github.com/Unjuno/gpu-control/actions/runs/52039215479)
used the tested commit `e95fd34fb5a92ee7a634fc9e95b6cb27232b7cd7`.
The OCI index is `sha256:ccc25da77443c7f6cb067c7b52f65880bb715d5a69a90f451ce1ce31004713cd`.
Its Linux amd64 image is `sha256:620cdd95730d7b649b7287843bd52ab03fac341de51fbfd586ef8113c623118b`.
All ten staged Python files and the entrypoint matched the fixed source.
The single-use publisher was removed. Publication alone does not prove
service rollout, CUDA use, provider billing or worker release.

## Free ZeroGPU operation

A monthly review remains bounded to the exact build, private receiver and
UTC billing cycle. The operator can explicitly review a new month without
rotating credentials or rebuilding an unchanged adapter. No review rolls
over. Existing stop records remain effective across cycles. Each short
interactive evaluation still requires fresh quota and billing evidence,
the original daily limits and no paid fallback.

### Live ZeroGPU follow-up and cross-chat recovery

The local rolling preflight limit cleared at 03:08:52 UTC. No request
was made to change that limit. At 03:10:59 UTC the production owner used
the MCP on Sites v193 to dispatch one `examples/owner_tensor_projection.py`
evaluation at the same pinned GitHub commit as the Kaggle evaluation above.
The private ZeroGPU receiver ran `8f956f0c90ca6f50b5cd8d20a1e87d5bb40c6662`.
The Modal adapter was `120a02d01fc2a96ec74047e025e9f12b8660fec6`.
The run used a 30-second plan with zero GPU and additional-charge ceilings
and a separate $0.10 reservation against included Modal credits.

- The owner list grew by exactly one dispatch and contained no unsent plan.
  Its result matched the individual status and the bound receiver observation.
- Two synchronized CUDA matrix products were observed across 11 tensor
  commands. Exit code was 0. The expected 64-row output is the sum of
  `5*i + 1` from 0 to 63, or 10,144. Independently encoding those metrics
  reproduced the 35-byte document and SHA-256
  `bae24f7685893174a8822324d27083c71dbd9e16cbc33c4661c8c89c38b32f58`.
- The result remains `completed_gpu_unverified` for the full program.
  GPU release and temporary file removal were confirmed. There was no
  checkpoint for this evaluation. HF usage cost and the Modal workspace's
  billed amount both read $0 after the test. These are account observations,
  not per-job invoices.
- A separate normal ChatGPT conversation retrieved the newest projection by
  name with no user-supplied ID or expected number. The reply matched the
  commit prefix, sum, exit code, synchronized operations and cleanup. The
  host requested a one-time approval for status. The existing operation can
  advance a live job, which motivates a stored-only mode with the same
  permissions and a separate test of that mode.

The RunPod endpoint reported a compatible RTX A5000 and returned a
120-second estimate of $0.205765 before control costs. The earlier
executable plan expired unsent. A later ChatGPT preview reproduced the
price and the distinction between reservation and prepaid exposure.
Neither observation establishes that a RunPod job ran.
