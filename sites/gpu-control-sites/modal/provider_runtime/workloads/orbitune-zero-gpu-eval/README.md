---
title: GPU Control Orbitune ZeroGPU Evaluation
emoji: 🔒
colorFrom: gray
colorTo: blue
sdk: gradio
sdk_version: 6.32.0
python_version: 3.12.12
app_file: app.py
pinned: false
---

# Orbitune ZeroGPU evaluation Space

This is the reviewed three-endpoint contract consumed by
`HuggingFaceSpaceBackend`. Deploy it only to an allowlisted private Space.
Public visibility would let direct callers bypass Gateway approval and quota
checks and consume the owner's ZeroGPU allocation. Before deployment:

1. Build the upload payload with `stage_orbitune_zero_gpu_space()` from a clean
   checkout of the Orbitune source referenced by `huggingface_evaluation` in
   `workloads/registry.json`; do not vendor a floating tree.
2. Use the checked-in `requirements.txt` with the README `sdk_version`. ZeroGPU
   supplies a supported PyTorch runtime, so do not add an independently floating
   or incompatible PyTorch requirement.
3. Configure ZeroGPU `large`, set `GPU_CONTROL_HF_ARTIFACT_REPO` to the one
   allowlisted private model repository, and set `HF_READ_TOKEN` to a distinct
   read-only token. Never reuse the worker write token.
4. Record the exact Space commit and compute the contract digest with
   `space_contract_digest(space_id, revision)` for the workload registry.
5. Confirm `view_api(return_format="dict")` exposes no unnamed endpoints and
   exactly `/evaluate`, `/status`, and `/cancel`, including the registered input
   labels/components and a single JSON result.

The app does not persist results across a Space restart. A missing request is
reported as unknown, never as failed or re-evaluated automatically. GPU Control
surfaces this as `PROVIDER_STATE_UNAVAILABLE`; retry status for the same run,
and do not create a replacement run based on the missing receipt.

The `/cancel` endpoint reports unsupported. It cannot prove that an allocated
GPU function was interrupted, so the provider registry advertises status-only
reconciliation after acceptance.

