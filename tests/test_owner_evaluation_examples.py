"""Offline fixture checks, never evidence of a CUDA device."""
import json
from pathlib import Path
import runpy
import struct
import sys
from types import SimpleNamespace

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def test_cuda_example_never_falls_back_to_cpu(tmp_path, monkeypatch):
    import ctypes

    def unavailable(name):
        assert name == 'libcuda.so.1'
        raise OSError('no driver')

    monkeypatch.setattr(ctypes, 'CDLL', unavailable)
    monkeypatch.setenv('GPU_CONTROL_CHECKPOINT_DIR', str(tmp_path))
    with pytest.raises(OSError, match='no driver'):
        runpy.run_path(str(EXAMPLES / 'owner_cuda_evaluation.py'), run_name='__main__')
    assert not (tmp_path / 'metrics.json').exists()


@pytest.mark.parametrize('corrupt', [False, True])
def test_tensor_example_verifies_the_entire_result(tmp_path, monkeypatch, corrupt):
    released = []

    class Matrix:
        def __init__(self, rows, columns, data):
            self.rows = rows
            self.columns = columns
            self.values = struct.unpack(f'<{rows*columns}f', data)

        def __matmul__(self, other):
            assert self.columns == other.rows == 4 and other.columns == 1
            values = [sum(self.values[i*4+j]*other.values[j] for j in range(4))
                      for i in range(self.rows)]
            if corrupt:
                values[-1] += 1
            return Matrix(self.rows, 1, struct.pack('<256f', *values))

        def read(self):
            return struct.pack('<256f', *self.values)

        def release(self):
            released.append(self)

    monkeypatch.setitem(sys.modules, 'tensor_client', SimpleNamespace(matrix=Matrix))
    monkeypatch.setenv('GPU_CONTROL_CHECKPOINT_DIR', str(tmp_path))
    script = str(EXAMPLES / 'owner_tensor_evaluation.py')
    out = tmp_path / 'metrics.json'
    if corrupt:
        with pytest.raises(RuntimeError, match='linear output mismatch'):
            runpy.run_path(script, run_name='__main__')
        assert not out.exists()
    else:
        runpy.run_path(script, run_name='__main__')
        assert json.loads(out.read_text()) == {'rows': 256, 'output_sum': 1310720}
    assert len(set(released)) == 3
