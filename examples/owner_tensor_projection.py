"""Check a two-layer projection through the isolated ZeroGPU matrix broker."""
import json
import os
from pathlib import Path
import struct


def evaluate():
    from tensor_client import matrix

    # Each row [i, 1] is projected to [2i + 1, i - 1] and then to 5i + 1.
    rows = 64
    inputs = [value for i in range(rows) for value in (i, 1)]
    x = matrix(rows, 2, struct.pack('<128f', *inputs))
    first = matrix(2, 2, struct.pack('<4f', 2, 1, 1, -1))
    second = matrix(2, 1, struct.pack('<2f', 2, 1))
    hidden = x @ first
    target = hidden @ second
    result = struct.unpack('<64f', target.read())
    for tensor in (target, hidden, second, first, x):
        tensor.release()
    if list(result) != [5*i+1 for i in range(rows)]:
        raise RuntimeError('projection output mismatch')
    return {'rows': rows, 'output_sum': sum(result)}


if __name__ == '__main__':
    destination = Path(os.environ['GPU_CONTROL_CHECKPOINT_DIR']) / 'metrics.json'
    destination.write_text(json.dumps(evaluate()), encoding='utf-8')
