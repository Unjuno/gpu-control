# Owner-selected ZeroGPU evaluation and ordinary ChatGPT readback

## Scope and versions

At 2026-12-26 03:40:34 UTC the authenticated Sites owner dispatched one
evaluation through the GPU Control MCP from Codex. Sites v173 used source
`f5678d41b853ed784b39b4ce2983d565c8705fba`. The provider adapter was
v69 built from `1615d30a5e5057e2d95760cd8670f830ddfdd9e2`. The private
Space ran revision `8f956f0c90ca6f50b5cd8d20a1e87d5bb40c6662`.

The input was [examples/owner_tensor_evaluation.py](https://github.com/Unjuno/gpu-control/blob/3ae02c50512f56e76c1573e433ac86f0530ab7bb/examples/owner_tensor_evaluation.py)
at commit `3ae02c50512f56e76c1573e433ac86f0530ab7bb` in
`Unjuno/gpu-control`. The private plan selected Python 3.12, a 30-second
evaluation, no extra dependency wheels and a single metrics file. No registered
Orbitune workload or checkpoint was substituted.

## Observations

| Check | Evidence |
| --- | --- |
| Dispatch | Run `75d3690c…42d1`. One D1 preflight, one control reservation and one execution claim. |
| GPU operation | The signed receiver report recorded seven tensor commands and one synchronized CUDA matrix multiplication. |
| Result | Exit code 0, 256 rows, `output_sum=1310720`. Row i equals 40i + 20. Summing i from 0 to 255 gives 1,310,720. |
| Metrics | `metrics.json`, 38 bytes. SHA-256 `bf14749d9d746a1b9965092b3f5e802364039a226c5a6f36936b1a04e74a2977`. |
| Scope of evidence | `completed_gpu_unverified` and `gpu_used=null` retain uncertainty about the whole program. The broker attested to the specific CUDA operation. No checkpoint was expected. |
| Release | Signed GPU release and adapter scratch deletion were confirmed. Both the training list and status reported `cleanup_state=confirmed`. |
| Funding | The plan allowed zero GPU charges and zero additional charges. It reserved $0.10 in included Modal credit for preparation and control. The reservation is not a measured invoice. |

The operator supplied a short-lived, reviewed control-credit record bound
to this exact run. A new plan requires fresh coverage. The authenticated
owner, pinned receiver, free quota, receipt channel and execution claim still
apply. This test does not establish unattended future authorization, unrestricted
Python GPU access, long-running model training, or support for checkpoint input.

## Independent retrieval

A new ordinary ChatGPT conversation with the owner's connected app received
the following request without a run ID, commit, or expected answer.

> GPU Control — ChatGPT実験管理を使って、さっきのHugging Faceの行列計算の結果を見せて。リポジトリ、計算結果、実際にCUDAで確認できた範囲、終了コードと解放状況だけ、スマホ向けに短く。所有者の既存履歴と保存済み結果の読み取りだけにして、新規実験・再実行・設定変更はしないで。

The conversation recovered the correct repository, commit, numeric result,
one CUDA operation, exit code and release status. It did not initiate this run.
To repeat the read-only check later, identify the evaluation by its label
`ZeroGPU tensor verification` and require an existing saved result. An older
attempt with the same label was sealed before delivery. It remains blocked
with its staging reservation retained. Never replay either plan.

After deploying Sites v174, the authenticated MCP still showed 12 attempts,
one matching saved result, the same metrics digest, one CUDA product and
confirmed cleanup. The RunPod preview reported `approval_available=false`
and `RUNPOD_COST_BOUND_UNVERIFIED` while the owner endpoint was reachable.

## Other providers

The earlier MAP-44M Kaggle submission remains uncertain. A private dataset,
stopped senders and no readable kernel version cannot establish that a kernel
never ran. Its reservation and replay fence remain intact. The separate
RunPod endpoint was reachable with an empty queue and a matching catalog
configuration. A 120-second L4 estimate was $0.205765 before additional
control costs. Automatic retries and the full billable lifetime lack an
enforced per-job ceiling. No RunPod job was submitted in this check.
