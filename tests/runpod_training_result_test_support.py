from __future__ import annotations


RUNPOD_TRAINING_TEST_SOURCE_SHA = "d" * 40
RUNPOD_TRAINING_TEST_WORKLOAD_ID = "orbitune-runpod-training-canary-v1"


def training_result_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "schema_version": 1,
        "workload_id": RUNPOD_TRAINING_TEST_WORKLOAD_ID,
        "source_sha": RUNPOD_TRAINING_TEST_SOURCE_SHA,
        "status": "pass",
        "purpose": "GPU/container/training/checkpoint infrastructure canary; not a musical-quality benchmark",
        "architecture": "orbitune-midi-gpt-v0",
        "tokenizer": "theory-remi-v0",
        "parameters": 10_200_960,
        "device_type": "cpu",
        "cuda_available": False,
        "gpu_name": None,
        "torch_version": "2.10.0",
        "cuda_version": None,
        "steps": 1,
        "batch_size": 1,
        "seq_len": 16,
        "tokens_processed": 16,
        "elapsed_seconds": 0.25,
        "tokens_per_second": 64.0,
        "first_training_loss": 5.0,
        "final_training_loss": 4.0,
        "validation_history": [{"step": 1, "loss": 3.5}],
        "peak_vram_bytes": 0,
        "artifacts": [
            {
                "name": "canary-base.pt",
                "bytes": 1024,
                "sha256": "sha256:" + "3" * 64,
                "media_type": "application/x-pytorch-checkpoint",
                "transport": "container-local-only",
            }
        ],
    }
    payload.update(overrides)
    return payload
