# RunPod owner endpoint preparation — 2026-12-15

This is setup evidence, not an accepted owner-repository GPU execution.

- The candidate from `eb5a4eb2bcb9996df8e6255f8fa047b0edf13f3d` was published as `ghcr.io/unjuno/gpu-control-runpod-owner@sha256:4b780d6a67e46051ab0b70c66149afcf959423fb28ab5df118353a0a5d458113`. Anonymous registry access to the exact digest returned 200. The CI image smoke test and publication do not prove live execution.
- Endpoint `wyi6qob3xo1rjq` was created with that image, one L4 selected, zero active workers, one maximum worker and a five-second idle timeout. Creation unexpectedly initialized one worker without a job. That worker was terminated; the provider UI subsequently showed no workers and no running or queued jobs. The displayed cost was $0.00; final provider charges for initialization were not independently established.
- A newly issued read-only credential, stored separately from the existing execution credential, returned 200 for the fixed management endpoints and GPU catalog. The key value is not recorded here.
- Authenticated Developer API readback of the newly created endpoint returned `timeout=600000`, pool `AMPERE_24` with other GPU models excluded, and omitted `env` and `ports`. The current `verifyOwnerRunpodOffer` expects an endpoint timeout between 5000 and 30000, a single-model catalog pool, explicit empty `ports`, and exactly two verified environment variables. Thus it cannot accept this real response as currently observed. Do not bypass the checks or mark this endpoint ready; identify authoritative representations and adapt the contract with tests first.
- The required callback-enable and image-digest environment settings were prepared in the provider UI but not saved. A separate endpoint-scoped run/status/cancel key was prepared but not created pending the required user confirmation.

No job was submitted. GPU execution, provider-specific spending, output upload, cancellation and cleanup after a job are unverified. Sites admission remains closed.
