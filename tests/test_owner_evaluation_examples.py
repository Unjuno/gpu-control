"""Offline fixture checks, never evidence of a CUDA device."""
import json
from pathlib import Path
import runpy
import struct
import sys
from types import SimpleNamespace

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


@pytest.mark.parametrize('example', [
    'owner_cuda_evaluation.py', 'owner_cuda_distances.py', 'owner_cuda_relu.py',
])
def test_cuda_example_never_falls_back_to_cpu(tmp_path, monkeypatch, example):
    import ctypes

    def unavailable(name):
        assert name == 'libcuda.so.1'
        raise OSError('no driver')

    monkeypatch.setattr(ctypes, 'CDLL', unavailable)
    monkeypatch.setenv('GPU_CONTROL_CHECKPOINT_DIR', str(tmp_path))
    with pytest.raises(OSError, match='no driver'):
        runpy.run_path(str(EXAMPLES / example), run_name='__main__')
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


def test_distance_reference_rejects_incomplete_or_corrupt_output():
    module=runpy.run_path(str(EXAMPLES / 'owner_cuda_distances.py'))
    n=module['ROWS']
    check=module['checked_metrics']
    expected=[sum((i%256+j-k)**2 for j,k in enumerate([1,2,3,4])) for i in range(n)]
    assert check(expected,100)=={'rows':65536,'launches':100,'mean_squared_distance':sum(expected)/n}
    with pytest.raises(RuntimeError): check(expected,0)
    with pytest.raises(RuntimeError): check(expected[:-1],100)
    expected[-1]+=1
    with pytest.raises(RuntimeError): check(expected,100)


def test_relu_reference_checks_every_score_and_threshold():
    module = runpy.run_path(str(EXAMPLES / "owner_cuda_relu.py"))
    check = module["checked_metrics"]
    scores = [max(x-y, 0) + max(y-x, 0) for y in range(256) for x in range(256)]
    assert check(scores, 1) == {
        "rows": 65536, "positive": 36672, "score_sum": 5592320, "launches": 1,
    }
    for invalid in (scores[:-1], scores + [0], [float('nan'), *scores[1:]]):
        with pytest.raises(RuntimeError):
            check(invalid, 1)
    with pytest.raises(RuntimeError):
        check(scores, 0)
    scores[64], scores[65] = scores[65], scores[64]
    with pytest.raises(RuntimeError):
        check(scores, 1)
