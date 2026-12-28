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
