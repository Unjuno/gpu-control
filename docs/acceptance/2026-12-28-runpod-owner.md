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
