# Owner-selected experiments on free GPU providers

Status: design in progress; neither provider accepts owner-selected source yet.
The existing Modal owner-training route and fixed Orbitune routes remain unchanged.

## Objective and contract

An authenticated owner selects an installed GitHub repository and immutable
commit. The existing source contract verifies `.gpu-control/experiment.json`,
the hash-locked dependencies, entrypoint, task and declared outputs. The agent
chooses a requested provider or presents an available free option; it does not
silently fall back to a paid provider. Persist the selected provider, source and
bundle digests, provider version, budget, result and cleanup under the owner's
run identity. An uncertain submit is reconciled, never repeated blindly.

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
  quota and eligible runtime must be checked per run. If such isolation or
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
Do not write plaintext source into public metadata or logs. Dependency packages
must be hash-verified and compatible with the provider runtime; no networked
workload installation or arbitrary shell interface is implied.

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
