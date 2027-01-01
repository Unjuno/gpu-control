"""Evaluate a synthetic linear layer through the restricted ZeroGPU tensor client."""
import json
import os
from pathlib import Path
import struct


def evaluate():
    from tensor_client import matrix

    data = matrix(256, 4, struct.pack("<1024f", *range(1024)))
    weights = matrix(4, 1, struct.pack("<4f", 1, 2, 3, 4))
    result = data @ weights
    values = struct.unpack("<256f", result.read())
    for tensor in (result, weights, data):
        tensor.release()
    if list(values) != [40*i+20 for i in range(256)]:
        raise RuntimeError("linear output mismatch")
    return {"rows": 256, "output_sum": sum(values)}


if __name__ == "__main__":
    destination = Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]) / "metrics.json"
    destination.write_text(json.dumps(evaluate()), encoding="utf-8")
