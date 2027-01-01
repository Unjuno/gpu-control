"""Per-evaluation tensor operations for a trusted ZeroGPU parent.

A disposable restricted child supplies one bounded binary command at a time.
No pickle, filenames, Python expressions, modules or user-chosen device names
cross the boundary. A caller must still own process lifetime, identity, quota,
input verification and result storage. No shared tensor cache across runs.
"""
import math
import struct
import time

# Network byte order for command metadata, little-endian float32 payloads.
HEADER = struct.Struct('>BII')
MAX_VALUES = 4 * 1024 * 1024
MAX_RESIDENT = 64 * 1024 * 1024
MAX_TRANSFER = 256 * 1024 * 1024
MAX_MULTIPLIES = 32 * 1024**3
MAX_COMMANDS = 2048


class TensorBroker:
    def __init__(self, *, deadline):
        if type(deadline) not in (int, float) or not 0 < deadline - time.monotonic() <= 60:
            raise ValueError('invalid_deadline')
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError('cuda_required')
        self._initialize(torch, deadline, 'cuda:0')

    def _initialize(self, torch, deadline, device):
        self.torch, self.deadline, self.device = torch, deadline, device
        self.tensors = {}
        self.count = self.resident = self.transfer = self.multiplies = 0
        self.cuda_matmuls = 0
        self.closed = False

    def close(self):
        self.tensors.clear()
        self.closed = True

    def _store(self, value, shape):
        if tuple(value.shape) != shape or value.dtype != self.torch.float32 or str(value.device) != self.device:
            raise ValueError('unexpected_tensor')
        self.resident += math.prod(shape)
        self.tensors[self.count] = value
        return struct.pack('>I', self.count)

    def apply(self, frame):
        try:
            return self._apply(frame)
        except Exception:
            self.close()
            raise

    def _apply(self, frame):
        if self.closed or time.monotonic() >= self.deadline or self.count >= MAX_COMMANDS:
            raise RuntimeError('broker_closed')
        if type(frame) is not bytes or not HEADER.size <= len(frame) <= HEADER.size + 4 * MAX_VALUES:
            raise ValueError('invalid_frame')
        self.count += 1
        op, a, b = HEADER.unpack_from(frame)
        if op == 1:
            shape = (a, b)
            if not 1 <= a <= 65536 or not 1 <= b <= 65536 or a*b > MAX_VALUES or len(frame) != HEADER.size + 4*a*b:
                raise ValueError('invalid_matrix')
            self.transfer += 4*a*b
        else:
            if len(frame) != HEADER.size or a not in self.tensors:
                raise ValueError('invalid_operand')
            x = self.tensors[a]
            if op in (2, 3, 9):
                if b not in self.tensors:
                    raise ValueError('invalid_operand')
                y = self.tensors[b]
                if op == 2:
                    if x.shape[1] != y.shape[0]:
                        raise ValueError('incompatible_product')
                    shape = (x.shape[0], y.shape[1])
                    self.multiplies += math.prod(shape) * x.shape[1]
                else:
                    if tuple(y.shape) not in (tuple(x.shape), (1, x.shape[1])):
                        raise ValueError('invalid_broadcast')
                    shape = tuple(x.shape)
            elif b or op not in (4, 5, 6, 7, 8, 10, 11):
                raise ValueError('unknown_command')
            elif op == 7:
                self.resident -= x.numel()
                del self.tensors[a]
                return b''
            elif op == 8:
                self.transfer += 4*x.numel()
                if self.transfer > MAX_TRANSFER:
                    raise ValueError('transfer_limit')
                cpu = x.detach().to('cpu', copy=True).contiguous()
                return bytes(cpu.untyped_storage())
            else:
                shape = tuple(reversed(x.shape)) if op == 6 else tuple(x.shape)
        if (math.prod(shape) > MAX_VALUES or self.resident + math.prod(shape) > MAX_RESIDENT or
                self.transfer > MAX_TRANSFER or self.multiplies > MAX_MULTIPLIES):
            raise ValueError('compute_limit')
        t = self.torch
        with t.inference_mode():
            if op == 1:
                result = t.frombuffer(bytearray(frame[HEADER.size:]), dtype=t.float32).reshape(shape).to(self.device)
            elif op == 2:
                result = t.mm(x, y)
                if result.is_cuda:
                    t.cuda.synchronize(result.device)
                    self.cuda_matmuls += 1
            elif op == 3:
                result = x + y
            elif op == 4:
                result = t.nn.functional.gelu(x)
            elif op == 5:
                result = t.softmax(x, dim=-1)
            elif op == 6:
                result = x.t().contiguous().clone()
            elif op == 9:
                result = x * y
            elif op == 10:
                result = t.nn.functional.layer_norm(x, (shape[1],))
            else:
                result = t.nn.functional.silu(x)
            if time.monotonic() >= self.deadline:
                raise TimeoutError('evaluation_expired')
            return self._store(result, shape)
