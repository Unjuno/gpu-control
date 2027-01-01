# RunPod owner endpoint preparation — 2026-12-15

This is setup evidence, not an accepted owner-repository GPU execution.

- The candidate from `eb5a4eb2bcb9996df8e6255f8fa047b0edf13f3d` was published as `ghcr.io/unjuno/gpu-control-runpod-owner@sha256:4b780d6a67e46051ab0b70c66149afcf959423fb28ab5df118353a0a5d458113`. Anonymous registry access to the exact digest returned 200. The CI image smoke test and publication do not prove live execution.
- Endpoint `wyi6qob3xo1rjq` was created with that image, one L4 selected, zero active workers, one maximum worker and a five-second idle timeout. Creation unexpectedly initialized one worker without a job. That worker was terminated; the provider UI subsequently showed no workers and no running or queued jobs. The displayed cost was $0.00; final provider charges for initialization were not independently established.
- A newly issued read-only credential, stored separately from the existing execution credential, returned 200 for the fixed management endpoints and GPU catalog. The key value is not recorded here.
- Authenticated Developer API readback of the newly created endpoint returned `timeout=600000`, pool `AMPERE_24` with other GPU models excluded, and omitted `env` and `ports`. The current `verifyOwnerRunpodOffer` expects an endpoint timeout between 5000 and 30000, a single-model catalog pool, explicit empty `ports`, and exactly two verified environment variables. Thus it cannot accept this real response as currently observed. Do not bypass the checks or mark this endpoint ready; identify authoritative representations and adapt the contract with tests first.
- The required callback-enable and image-digest environment settings were prepared in the provider UI but not saved. A separate endpoint-scoped run/status/cancel key was prepared but not created pending the required user confirmation.

No job was submitted. GPU execution, provider-specific spending, output upload, cancellation and cleanup after a job are unverified. Sites admission remains closed.

## Later read-only observations

- The two callback configuration values were subsequently saved; see the current endpoint readback rather than the earlier unsaved-form observation above. Saving endpoint configuration initialized a worker; it was terminated and the UI then showed no workers. Initialization charges have not been independently established.
- On 2026-12-15 the Developer API v2 returned the endpoint's single `AMPERE_24` pool, three excluded GPU types, worker minimum zero and maximum one, five-second idle timeout, and a 30-second endpoint timeout. This is an exclusion list, not a provider-guaranteed exact GPU allowlist. A newly added pool member could be eligible without changing the stored exclusion list.
- The published legacy v1 OpenAPI describes an explicit `gpuTypeIds` list and identifies `https://rest.runpod.io/v1` as its server. A read-only request from a short-lived Modal CPU function failed with `ConnectionError`; a separate local DNS lookup also failed. Thus we cannot establish from that API whether it is currently usable or imposes an exact allowlist. An earlier probe to the v2 host using the v1 path returned 404 and is not evidence about the legacy API.
- GPU Control Sites version 124 includes a separate owner endpoint credential path, which fails closed if explicitly configured with an invalid key. The fixed canary credential remains separate. The owner endpoint credential has not been created or registered. Successful build, CI and authenticated list checks do not establish GPU execution or cleanup.

The owner endpoint admission remains closed. No RunPod job was submitted in these read-only checks.

## 2026-12-15: restricted execution credential and current capacity

The owner endpoint was inspected in the signed-in RunPod UI: zero jobs were
running or queued, active workers were zero, and the service reported the
selected GPU capacity as unavailable at that observation. The dashboard showed
no charges in the preceding 24 hours; this does not establish a per-job charge.

A new endpoint-scoped credential was created for the owner-repository endpoint
with Serverless read and write permissions only. The canary endpoint, Developer
API, and GraphQL were excluded. An initial key appeared in computer-use output
during cleanup; it was immediately disabled at RunPod and removed from Sites.
A replacement restricted key was created without printing its value and stored
as the `RUNPOD_OWNER_API_KEY` Sites Secret. Sites deployment of the existing
version succeeded with environment revision 82. The replacement expires on
2027-01-15; expiry is not automatic renewal. This records configuration only:
no endpoint operation using the replacement was verified, admission remains
closed, and no GPU job, result, resource cleanup, or actual cost was proven.

## Owner endpoint credential readback through Sites

Sites version 128, environment revision 83, was deployed with the owner endpoint
ID and the separately stored restricted owner credential. The authenticated
`training_preview` for the existing pinned `Unjuno/model-as-a-paper` source and
`runpod_gpu` returned `owner_endpoint_access=verified`; the request used the
RunPod endpoint's read-only health operation. The response continued to report
`execution_available=false` and `OWNER_RUNPOD_ADAPTER_NOT_READY`. This verifies
that the configured credential can read this endpoint from the live Sites
worker, not that it can submit, that GPU capacity is available, or that the
isolation, pricing, output, and cleanup gates are satisfied. No job was sent and
no worker was requested by this read.

## Replacement candidate for GPU observation

[Publication run 50610252681](https://github.com/Unjuno/gpu-control/actions/runs/50610252681)
built commit `8971ab7d443741a56bef255746d94c1711e868f2`.
Use the immutable reference
`ghcr.io/unjuno/gpu-control-runpod-owner@sha256:194eebe4f8a033efb47c7bc69eb345b61c760723007ae5b3aff55e5f2665a6c6`.
Anonymous registry verification resolved the same index by tag and digest,
verified the Linux amd64 manifest
`sha256:74a5227584492416791b0aec4f4507d02a0a8155dff9edaae7637e15923a72ce`,
and compared isolated_runner.py and serverless_handler.py from the image
layers byte-for-byte with the pinned commit. The one-shot workflow was removed.
The existing endpoint was left unchanged. Before any paid use, reconcile
the endpoint image, callback digest, Sites configuration and offer checks.
These registry checks do not establish allocation, isolation or GPU use.

## 2026-12-20 — owner worker release 3

The operator approved the image update. Before the change, the authenticated
endpoint reported no jobs in progress or queued and no running workers.
Release 3 updated the image to the verified index above and set the matching
GPU_CONTROL_IMAGE_DIGEST. Reloading the endpoint editor confirmed both fields.
Sites v142 environment revision 92 pinned the same image. The authenticated
repository preview returned the new digest and one eligible L4 in a four-model
pool. The provider displayed an idle L4 on release 3 and no billing in the
selected range. This is not final accounting or proof of workload execution.
No job was submitted. Catalog drafts remain non-executable. The provider's
hourly limit does not establish a hard per-job cap. Preserve the separate
owner approval, fresh offer, budget and queue checks.

## Standalone evaluation worker, 2026-12-27 UTC

[Publication run 52031532581](https://github.com/Unjuno/gpu-control/actions/runs/52031532581)
built the fixed source commit `7501ff7c9364e32ae47bb7e667c903fd3c2686c4`.
The approved image for the endpoint update is
`ghcr.io/unjuno/gpu-control-runpod-owner@sha256:1486bb3cca00992bab931be82ce3136339748c8b632a3b40aacdead1b9e70cfb`.
A registry read resolved the same bytes by tag and index digest, verified
the Linux amd64 manifest `sha256:f88f95431c35a0e6e820eeaa414485c2994231e65784a027f6db72a984e6d21e`
and checked its entrypoint. All ten Python files copied into the worker
matched their Git source bytes, including both files shared with the
Modal stager. The one-shot publication workflow was removed again.
This supports empty wheelhouses for the standalone evaluation contract.
Worker deployment, operator evidence, exact plan approval, GPU work and
release each require separate observations.
