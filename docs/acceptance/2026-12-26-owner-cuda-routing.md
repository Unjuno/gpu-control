# Owner repository evaluation on Kaggle and RunPod

## Scope of this verification

The previous owner-selected ZeroGPU test used a restricted tensor client.
Its evidence is in [the separate result](2026-12-26-owner-zerogpu.md).
The following observations concern other providers.

Before this change, the Sites environment referenced an older staging image
for both Kaggle and RunPod. The deployed Modal API and training function used
the same newer image. The adapter compares the runtime image against each
approved plan before creating a stage. This explains a potential rejection
of new plans. It provides no evidence about the earlier uncertain kernel.

## Offline tests

- The worker validated the repository-relative path at a pinned commit and
  normalized both shorthand and explicit requests to the same private
  experiment overlay. Tests rejected out-of-range runtime and cost values,
  extra package selection, checkpoint combinations and path traversal.
  A script needing third-party packages must use the locked workflow.
- The staging tests created real Git snapshots and generated a private
  Kaggle kernel with networking off. A local Python 3.13 fixture produced
  the expected value 45 without pip or a GPU. The RunPod staging test
  checked the canonical empty wheel archive and its separate content digest.
- The worker accepts the empty archive only with the matching evaluation
  manifest, generated lock, exact hashes and no arguments. Paid release
  still needs funding evidence attesting compatibility with this exact
  worker image. A catalog-only plan cannot be submitted.
- A mismatched build is visible without another provider request. The MCP
  result omits the private comparison hash and keeps an existing blocking
  reason. The release helper checks both Modal function images before
  reporting the three values to compare with Sites.

## Remaining live checks

Keep the unresolved Kaggle attempt untouched. A version and its owner-bound
evidence are required before concluding what happened. A new test cannot
resolve the old attempt. For RunPod, confirm deployment of a compatible
worker, external limits covering all charges, the empty queue and approval
of an exact paid plan. Do not claim that either provider ran the example
from a preview, an offline result or a successful deployment.

Use `examples/owner_cuda_evaluation.py` only for a separately authorized
acceptance run. For each of its 256 rows the expected output is `40*i+20`.
The expected sum is 1,310,720. Record the trusted GPU observation, returned
metrics and release confirmation separately.
