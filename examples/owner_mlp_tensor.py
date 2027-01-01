"""Two linear layers with a squared activation for RunPod or ZeroGPU."""
import json
import os
from pathlib import Path
import struct


def evaluate():
    from tensor_client import matrix

    def data(rows, cols, values):
        return matrix(rows, cols, struct.pack(f"<{rows * cols}f", *values))

    rows = [(i % 13, i % 7, i % 5, i % 3) for i in range(256)]
    inputs = data(len(rows), 4, [n for row in rows for n in row])
    w1 = data(4, 3, [1, 0, 2, 0, 1, 1, -1, 2, 0, 1, -1, 1])
    bias = data(1, 3, [2, 3, -4])
    w2 = data(3, 1, [1, 2, -1])
    projected = inputs @ w1
    hidden = projected + bias
    squared = hidden * hidden
    scores = squared @ w2
    values = struct.unpack("<256f", scores.read())
    for tensor in (scores, squared, hidden, projected, w2, bias, w1, inputs):
        tensor.release()

    # Check every row with an independent scalar expression. No CPU fallback.
    expected = [(a-c+d+2)**2 + 2*(b+2*c-d+3)**2 - (2*a+b+d-4)**2 for a, b, c, d in rows]
    if list(values) != expected:
        raise RuntimeError("prediction mismatch")
    return {"rows": len(rows), "score_sum": sum(values), "positive": sum(v > 0 for v in values),
            "minimum": min(values), "maximum": max(values)}


if __name__ == "__main__":
    target = Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]) / "metrics.json"
    target.write_text(json.dumps(evaluate()), encoding="utf-8")
