"""Child-side Python API. stdin/stdout are reserved for framed tensor requests."""
import struct
import sys


def _read(size):
    data = sys.stdin.buffer.read(size)
    if len(data) != size:
        raise EOFError('broker_disconnected')
    return data


def _request(op, a, b=0, payload=b''):
    frame = struct.pack('>BII', op, a, b) + payload
    sys.stdout.buffer.write(struct.pack('>I', len(frame)) + frame)
    sys.stdout.buffer.flush()
    size, = struct.unpack('>I', _read(4))
    if size > 16 * 1024**2:
        raise ValueError('invalid_response')
    data = _read(size)
    if op in (7, 8):
        return data
    return Tensor(struct.unpack('>I', data)[0])


def matrix(rows, columns, float32_le):
    return _request(1, rows, columns, float32_le)


class Tensor:
    def __init__(self, handle):
        self.handle = handle

    def __matmul__(self, other):
        return _request(2, self.handle, other.handle)

    def __add__(self, other):
        return _request(3, self.handle, other.handle)

    def __mul__(self, other):
        return _request(9, self.handle, other.handle)

    def gelu(self):
        return _request(4, self.handle)

    def softmax(self):
        return _request(5, self.handle)

    def transpose(self):
        return _request(6, self.handle)

    def layer_norm(self):
        return _request(10, self.handle)

    def silu(self):
        return _request(11, self.handle)

    def release(self):
        _request(7, self.handle)

    def read(self):
        return _request(8, self.handle)
