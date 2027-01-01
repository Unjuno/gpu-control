# Kaggle compute release in an ordinary owner chat

On 2027-01-01 Sites v210 (source `4d4a63c14c2bf628a81eb3124c65e0fdf6a46a04`,
environment revision 138) and the Modal adapter at
[`429ee48f`](https://github.com/Unjuno/gpu-control/commit/429ee48f50d4eba97f1e4fa1012a299edf5dad6c)
checked two previously completed private Version 1 notebooks. Both returned
exit 0. No training or evaluation was submitted during these checks.

| Entry point | Saved output | UTC check | GPU time reserved |
| --- | --- | --- | --- |
| `examples/owner_cuda_relu.py` | 65,536 rows, 36,672 positive scores, sum 5,592,320 | 07:06:42 | 0 seconds |
| `examples/owner_cuda_distances.py` | 65,536 rows, mean squared distance 85,854 | 07:06:54 | 0 seconds |

The private kernel, runner digest, dataset and kernel operation bindings,
source commit, plan fingerprint and owner matched. Each run had stop
receipts for the source stage and both senders. The authenticated Kaggle SDK
reported zero GPU time reserved by running sessions. The fixed control
reader also had to stop before the adapter returned evidence.

The new D1 receipts bind the observation time and metrics digest to the
same run. They leave results, dispatch holds and budget reservations intact.
The authenticated history retained 22 dispatches. The other 20 rows in
`training_list` were unchanged. Two earlier unresolved sends stayed on hold.
Anonymous MCP discovery returned HTTP 401.

## Reproduce with no provider calls

In an owner chat with GPU Control selected, ask the following.

> 前にKaggleで成功したReLUと距離計算について、保存済みの結果とGPU予約の解放状況を見せて。再送や外部照会はしないで。

The ordinary chat retrieved both files, metrics, and release status without
user-supplied IDs. `training_list`, `training_status` with `saved_only=true`,
`experiment_list` and the two cached `experiment_result` responses agreed.
The saved status returned `provider_contacted=false`.

For a different successful run with unknown cleanup, see the
[explicit check](../CHATGPT_SETUP.md#kaggle-release). Missing reservation
data or a nonzero account reservation cannot confirm that run's release.

## Interpretation

`cleanup_state=confirmed` here covers the GPU reservation at the time of
the check and the stopped control sandboxes. Retained data, physical device
reassignment and final billing are outside this scope. The two runs retain
`completed_gpu_unverified`. The requested T4 × 2 profile and the metrics
reported by the programs do not establish actual device utilization.
