# RunPod owner evaluation, December 28

One production MCP dispatch ran against Unjuno/gpu-control commit
7501ff7c9364e32ae47bb7e667c903fd3c2686c4, examples/owner_cuda_evaluation.py.
The RunPod transport completed but the Release 5 handler reported
OWNER_RUNPOD_EXECUTION_FAILED. There were no artifact receipts. The expected
sum 1310720 is an offline reference only. Do not replay this run.

Sites v199 recorded the failure for the accepted job. Two idle observations
spanned the worker timeout. Both temporary inputs have confirmed cleanup
receipts. A saved-only status read returned failed and confirmed without
provider contact. GPU use and the exact cause remain unverified.

## Replacement candidate

[Publication](https://github.com/Unjuno/gpu-control/actions/runs/52234792299)
used 36d014ae782324e3d6b629dced5f4350380ac06f. The entrypoint and all ten Python files in the
Linux amd64 image matched the checkout. The worker reports fixed failure
phases and bounds streamed inputs even when Content-Length is absent.
Header removal is a tested failure case, not an observed cause of this run.

- Index `sha256:0fe4aa24f085a4fcba6247b17938322f4754660a49f3bcdb797433f17c26337e`
- Linux amd64 `sha256:cecbf6468f636e7c4cf2c78a6135f90482493cef18e7b755d50dcff873b730a8`

Publication does not establish endpoint rollout or successful evaluation.

## Single-device candidate

Release 6 was visible on the dedicated endpoint. During the last preflight
there were zero active and queued jobs and one throttled A5000 worker.
The previous proposed plan expired without dispatch. No rerun was inferred.

[Publication](https://github.com/Unjuno/gpu-control/actions/runs/52279163773)
used f672a6ceb247051e33036aba4dfaf82ac3b472eb. All eight CI jobs passed on that
commit. The Linux amd64 entrypoint and all ten Python files in the pulled
image matched. The worker accepts a single assigned GPU with a nonzero
device minor and reports an isolated task error without treating a completed
HTTP transport as a successful evaluation. An explicit RTX A4000 profile is
also available in source. Existing plans keep their original GPU binding.

- Index sha256:81f56d3068bd17e5b548903f0ffd239f29571996c30024f4644a91351754767f
- Linux amd64 sha256:729532317302263a622b5da09045d2abd5f1d66f42d892b026c2efedbccba626

These are packaging and contract checks only. Resource availability, the
assignment of a particular minor, and successful CUDA execution require
independent observations.

## Production v201 and additional exact profiles

The authenticated preview matched Release 7, the exact A4000 and the
580000 micro-USD hourly rate. The 120-second request had a compute
estimate of 180029 micro-USD, including staging. The inventory showed
one throttled worker despite the empty queue on December 28 and again
on December 29. No approval or submission was requested on that estimate.
Saved-only reads returned the Kaggle, ZeroGPU and RunPod records without
provider calls. The private ZeroGPU deployment retained its existing
revision, credit limits and billing-cycle end on the updated adapter.

[Image publication](https://github.com/Unjuno/gpu-control/actions/runs/52282203552)
used 683d2003011a17a2cb1b940e6cdbb8bf0788a41e. Eight checks passed. The entrypoint
and ten Python files matched the Linux amd64 image. A40, RTX A6000 and
RTX 4090 each have separate contracts. A different or mixed device
selection cannot be substituted for the single GPU in an approved plan.

- Index sha256:112d261043026b194a57bcb531a238dc5387fb9766eea4fdfb69f316f6ef52eb
- Linux amd64 sha256:7aa1ae96fc1877ed0793aa962d26ea7f5863b9f82eab0c04a90379a33eb1cb33

The local Docker runtime denied creation of the isolated CPU namespace.
This is a local compatibility observation only. The worker must fail
closed if the selected provider cannot supply the required isolation.

## December 29, production v202

The deployed Sites source was 8c78a6a54194a417a96fd1cfbd012647dbe7d03b
at environment revision 127, with adapter 2e806edcfff66a99844237a11b1f734632c5e6a9.
The endpoint remained on Release 7. The authenticated preview matched
the A4000 quote and showed one throttled worker with zero jobs. No paid
plan was created. The ZeroGPU review retained its original expiry.

A fresh conversation identified the three most recent provider results by
provider alone. It distinguished the failed RunPod worker and confirmed
cleanup from the Kaggle distance (85854, cleanup unknown) and the two
ZeroGPU CUDA operations (10144, cleanup confirmed). The three saved-only
MCP status responses each reported zero provider contact. The private MCP
returned HTTP 401 without authentication.

The conversation quoted 60 seconds for the next ZeroGPU evaluation even
though the current interactive review allowed 30. Regression tests now
check both levels of the capability and both input descriptions. This
change leaves provider authorization and previously issued plans intact.
