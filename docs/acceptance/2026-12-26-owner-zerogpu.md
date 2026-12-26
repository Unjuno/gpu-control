# Owner-selected ZeroGPU evaluation and ordinary ChatGPT readback

## Registered evaluator and OAuth follow-up

The registered Orbitune evaluator consumes a private Kaggle archive. This is
a different Space from the owner-selected tensor client. Before changing
the registered evaluator, all nine of its existing entries were terminal
with confirmed cleanup. The updated private Space reported Running on Zero
at `8dcf9859299d12569dcba1180ab0ff56ff07a64d`. The displayed `app.py`
matched the local 11,946-byte file with SHA-256
`c08474177a61ac13470c118a9bccfdd82ed2bf798f2db12df497c6ea03d362de`.
This observation establishes deployment only.

The source lookup binds each exact archive to a successful, cleanup-confirmed
Kaggle result for the same owner. Raw references must pass that same check.
The checks run before preparation, before a new dispatch and at the execution
claim. The Space allows four uncompressed regular files with the publisher's
names and size bounds. Local tests exercise valid archives, invalid metadata,
duplicates, oversized members and mismatched source evidence without a GPU.

Migration 0083 adds an expiry marker for new anonymous OAuth client registrations.
Existing records remain unchanged. Owner-approved clients are retained.
Registration attempts reclaim expired unused rows, preserving clients with
live consent, code or token references. Concurrency tests check both quotas
with one slot left. The historical migrations and stored experiment data are
unchanged.

## ChatGPT submission and cross-chat result, 04:24 UTC

The ordinary ChatGPT client registered the requested branch and pinned
[the projection script](https://github.com/Unjuno/gpu-control/blob/9d1408a5da2b3ef93e9d6f66e9c48938c1889a05/examples/owner_tensor_projection.py).
At v175, a hand-assembled experiment manifest failed validation. The
owner ledger had no pending plan or submission for that source. Sites
v176 deployed the Worker change at `caba36764125f21ac708c2c3bd552fb7cdde6074`
using Sites source `aeea3e2d2f4e49f40a36ecdd3ecf961ccf9a3a14`, environment
revision 112. The adapter was v70 at `9d1408a5` and the private Space stayed
at the revision below. GitHub had eight successful checks. The deployment
kept the existing exclusion of the large Kaggle checkpoint export route.

The same conversation resumed with the registered commit, file and limits.
The user-facing request included no internal IDs or expected result. The
client presented the exact proposal. The operator checked the pinned file,
receiver, budget and expiry, then used **Allow once**. There was no permanent
grant. The normalized plan matched the no-wheel contract. The client UI
did not prove which representation of the input it sent.

| Observation | Verified result |
| --- | --- |
| Dispatch | `2a0b91a7…0124`, 04:24:48 UTC. One mandatory preflight, one reservation and one matching GPU execution claim in D1. The owner history grew by one. |
| Compute | 64 rows, sum 10,144. Two synchronized CUDA matrix products among 11 tensor commands. Independently, summing 5i + 1 from i = 0 through 63 gives 10,144. |
| Receipt | Exit 0. `metrics.json` was 35 bytes with SHA-256 `bae24f7685893174a8822324d27083c71dbd9e16cbc33c4661c8c89c38b32f58`. No checkpoint was requested. |
| Result and cleanup | List and detail agreed on `completed_gpu_unverified` and `cleanup_state=confirmed`. Whole-program GPU usage is unknown. The private broker confirmed the CUDA products, GPU release and scratch cleanup. |
| Billing | GPU and additional-charge caps were $0. The $0.10 Modal reservation is a ceiling. The later account read showed $0 billed across the workspace and zero HF prepaid balance. No invoice attribution per run was available. |
| Capacity | The single reviewed v175 window slot was used. Neither completion nor a successful readback makes a subsequent request eligible. |

A fresh ChatGPT conversation received only the following read-only request.
It returned the correct experiment, sum, rows, CUDA count and release details
in four lines without submitting another job.

> GPU Control — ChatGPT実験管理で、前にHugging Faceでやった直近の実験の結果を見せて。何を実行したか、計算結果、実際にGPUで確認できた処理と解放状況をスマホ向けに4行以内で。既存の記録を読むだけで、新規の実験や再実行、設定変更は禁止。

When repeating the check later, specify `owner_tensor_projection` so a
newer experiment cannot be mistaken for this result.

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

## Interactive owner evaluation through ChatGPT, Sites v184

The owner selected `examples/owner_tensor_evaluation.py` at
`9d1408a5da2b3ef93e9d6f66e9c48938c1889a05` in this repository. ChatGPT
initially reused an unrelated 64-row projection at the same commit. After
the filename was clarified, the chat created one new plan and submitted
it once. The authenticated history grew by one run. The terminal result was
still readable about fourteen hours later. One synchronized CUDA matrix
multiplication was observed. The Space confirmed GPU release and scratch
deletion. The report leaves whole-program GPU use unverified.

The 256-row result summed to 1,310,720. Reconstructing the expected
38-byte `metrics.json` with `json.dumps({"rows":256,"output_sum":sum(40.0*i+20 for i in range(256))})`
reproduced the reported SHA-256. This checks the reported digest against
the expected output without downloading an artifact. HF showed 0.1 of
5 minutes used and zero charges. The Modal workspace reported zero billed
charges at the later check. These are account snapshots, not per-run invoices.

The private operator decision is scoped to the active provider build and
December billing cycle. Future submits must pass live checks. A change
of build or billing cycle needs a fresh review. Never copy a prior receipt.
