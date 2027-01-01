import platform
import runpy
import struct
import subprocess
import sys
import time
from types import SimpleNamespace
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[1] / 'workloads/hf-owner'
sys.path.insert(0, str(BASE))
try:
    import tensor_broker as tb
    import tensor_worker as tw
finally:
    sys.path.pop(0)


def frame(op, a, b=0, payload=b''):
    return tb.HEADER.pack(op, a, b) + payload


def cpu_broker():
    broker = tb.TensorBroker.__new__(tb.TensorBroker)
    broker._initialize(None, time.monotonic()+10, 'cpu')
    return broker


@pytest.mark.parametrize('request_bytes', [
    b'', frame(0, 1), frame(1, 0, 1), frame(1, 4, 4, b'too short'),
    frame(1, 2**32-1, 1), frame(2, 1, 2), frame(255, 0, 0)])
def test_malformed_tensor_cannot_continue(request_bytes):
    broker = cpu_broker()
    with pytest.raises(ValueError):
        broker.apply(request_bytes)
    assert broker.closed and not broker.tensors
    with pytest.raises(RuntimeError):
        broker.apply(frame(1, 1, 1, bytes(4)))


def test_garbage_frame_reaps_sender_and_drops_state():
    broker = cpu_broker()
    child = subprocess.Popen([sys.executable, '-I', '-c',
        'import os,time;os.write(1,bytes([255])*4);time.sleep(30)'],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={})
    with pytest.raises(ValueError, match='invalid_frame'):
        tw._serve(child, broker)
    assert broker.closed and child.returncode is not None


def test_deadline_closes_blocked_sender():
    broker = cpu_broker()
    child = subprocess.Popen([sys.executable, '-I', '-c','import time;time.sleep(30)'],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={})
    broker.deadline = time.monotonic()+0.1
    with pytest.raises(TimeoutError):
        tw._serve(child, broker)
    assert broker.closed and child.returncode is not None


def test_cpu_cannot_report_gpu(monkeypatch):
    monkeypatch.setattr(tw,'TensorBroker',lambda **_: cpu_broker())
    monkeypatch.setattr(tw,'_launch',lambda *_: {'synchronized_cuda_matmuls':0})
    with pytest.raises(RuntimeError,match='gpu_operation_unverified'):
        tw.evaluate('source','work','main.py',[],deadline=time.monotonic()+1)


@pytest.mark.skipif(sys.platform != 'linux' or platform.machine() != 'x86_64', reason='Linux x86_64')
def test_real_restricted_child_and_binary_exchange(tmp_path):
    source, scratch = tmp_path/'source', tmp_path/'scratch'
    source.mkdir()
    scratch.mkdir()
    (scratch/'result').touch()
    (source/'main.py').write_text("""
import tensor_client as tc
import struct, socket, sys
assert sys.argv[1:]==['sample']
try:
    socket.socket()
except PermissionError:
    pass
else:
    raise RuntimeError()
a=tc.matrix(1,2,struct.pack('<2f',2,3))
b=tc.matrix(2,1,struct.pack('<2f',4,5))
out=a@b
with open('result','wb') as f:
    f.write(out.read())
a.release()
""")
    broker = cpu_broker()
    frames = []
    def mock(data):
        frames.append(data)
        return [struct.pack('>I', n) for n in (1,2,3)][len(frames)-1] if len(frames)<=3 else (
            struct.pack('<f',23) if len(frames)==4 else b'')
    broker.apply = mock
    result = tw._launch(broker, source, scratch, 'main.py', ['sample'])
    assert result['synchronized_cuda_matmuls']==0
    assert frames==[frame(1,1,2,struct.pack('<2f',2,3)),frame(1,2,1,struct.pack('<2f',4,5)),
                    frame(2,1,2),frame(8,3),frame(7,1)]
    assert (scratch/'result').read_bytes()==struct.pack('<f',23)
    assert broker.closed


def test_torch_attention_matches_reference():
    torch = pytest.importorskip('torch')
    broker = cpu_broker()
    broker.torch = torch
    a=torch.tensor([[1.,2.], [3.,4.]])
    def send(op,x,y=0,data=b''):
        return struct.unpack('>I',broker.apply(frame(op,x,y,data)))[0]
    x=send(1,2,2,struct.pack('<4f',1,2,3,4))
    scores=send(2,x,send(6,x))
    weights=send(5,scores)
    out=send(2,weights,x)
    result=torch.tensor(struct.unpack('<4f',broker.apply(frame(8,out)))).reshape(2,2)
    torch.testing.assert_close(result, torch.softmax(a@a.T,dim=-1)@a)
    assert broker.cuda_matmuls==0
    broker.apply(frame(7,out))
    with pytest.raises(ValueError):
        broker.apply(frame(8,out))


def test_two_layer_repository_example_has_independent_numeric_oracle(monkeypatch):
    # Arithmetic only. This fixture is deliberately unable to attest a GPU.
    live = []
    multiplies = []
    class Matrix:
        def __init__(self, rows):
            self.rows=rows
            live.append(self)
        def __matmul__(self, other):
            multiplies.append((len(self.rows),len(other.rows)))
            return Matrix([[sum(a*b for a,b in zip(row,col,strict=True)) for col in zip(*other.rows)]
                           for row in self.rows])
        def read(self):
            return struct.pack('<64f',*(row[0] for row in self.rows))
        def release(self):
            live.remove(self)
    def matrix(n,m,payload):
        values=struct.unpack(f'<{n*m}f',payload)
        return Matrix([values[i*m:(i+1)*m] for i in range(n)])
    monkeypatch.setitem(sys.modules,'tensor_client',SimpleNamespace(matrix=matrix))
    script=BASE.parents[1]/'examples'/'owner_tensor_projection.py'
    result=runpy.run_path(str(script))['evaluate']()
    assert result=={'rows':64,'output_sum':10144}
    assert multiplies==[(64,2),(64,2)]
    assert not live
