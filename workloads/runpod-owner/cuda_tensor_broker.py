"""Bounded binary tensor_client protocol for the one-job RunPod worker.

Only the trusted broker has a CUDA context. Device addresses, kernel selection
and sizes are derived from checked tensor shapes, never from owner pointers,
driver calls, paths, expressions or supplied GPU programs.
"""
import ctypes as c
import math
from pathlib import Path
import struct
import time

from tensor_broker import (HEADER, MAX_COMMANDS, MAX_MULTIPLIES, MAX_RESIDENT,
                           MAX_TRANSFER, MAX_VALUES)


class Device:
    def __init__(self):
        self.lib = c.CDLL("libcuda.so.1")
        self.call("cuInit", 0)
        count, device = c.c_int(), c.c_int()
        self.call("cuDeviceGetCount", c.byref(count))
        if count.value != 1:
            raise RuntimeError("expected_one_device")
        self.call("cuDeviceGet", c.byref(device), 0)
        major, minor = c.c_int(), c.c_int()
        self.call("cuDeviceGetAttribute", c.byref(major), 75, device)
        self.call("cuDeviceGetAttribute", c.byref(minor), 76, device)
        arch = (major.value, minor.value)
        if arch not in {(7, 5), (8, 6), (8, 9)}:
            raise RuntimeError("unsupported_cuda_architecture")
        path = Path(__file__).with_name("kernels") / f"sm_{arch[0]}{arch[1]}.cubin"
        self.ctx, module, self.kernel = c.c_void_p(), c.c_void_p(), c.c_void_p()
        self.call("cuCtxCreate_v2", c.byref(self.ctx), 0, device)
        try:
            self.call("cuModuleLoad", c.byref(module), bytes(path))
            self.call("cuModuleGetFunction", c.byref(self.kernel), module, b"tensor")
        except Exception:
            self.close()
            raise

    def call(self, name, *args):
        if getattr(self.lib, name)(*args):
            raise RuntimeError("cuda_driver_failed")

    def close(self):
        if self.ctx.value:
            self.call("cuCtxDestroy_v2", self.ctx)
            self.ctx = c.c_void_p()

    def free(self, address):
        self.call("cuMemFree_v2", address)

    def read(self, address, n):
        buf = c.create_string_buffer(n * 4)
        self.call("cuMemcpyDtoH_v2", buf, address, c.c_size_t(len(buf)))
        return buf.raw

    def compute(self, op, shape, x, y, payload):
        rows, cols = shape
        dst = c.c_uint64()
        size = c.c_size_t(4 * rows * cols)
        self.call("cuMemAlloc_v2", c.byref(dst), size)
        # No result is published until the whole operation has synchronized.
        if op == 1:
            self.call("cuMemcpyHtoD_v2", dst, payload, size)
        else:
            values = [c.c_uint(v) for v in (op, rows, cols, x[0][1], y[0][0] if y else 0)]
            values.extend((x[1], y[1] if y else c.c_uint64(), dst))
            params = (c.c_void_p * len(values))(*(c.addressof(v) for v in values))
            work = rows if op in (5, 10) else rows * cols
            self.call("cuLaunchKernel", self.kernel, (work + 255) // 256, 1, 1, 256, 1, 1,
                      0, None, params, None)
        self.call("cuCtxSynchronize")
        return dst


class CudaBroker:
    def __init__(self, deadline):
        if not 0 < deadline - time.monotonic() <= 3000:
            raise ValueError("invalid_deadline")
        self.deadline, self.device = deadline, Device()
        self.count = self.resident = self.transfer = self.multiplies = self.cuda_matmuls = 0
        self.tensors = {}

    def close(self):
        self.tensors.clear()
        self.device.close()

    def apply(self, frame):
        if self.count >= MAX_COMMANDS or time.monotonic() >= self.deadline:
            raise RuntimeError("tensor_limit")
        if type(frame) is not bytes or not HEADER.size <= len(frame) <= HEADER.size + 4 * MAX_VALUES:
            raise ValueError("invalid_frame")
        self.count += 1
        op, a, b = HEADER.unpack_from(frame)
        x = y = None
        if op == 1:
            shape = (a, b)
            if not 1 <= a <= 65536 or not 1 <= b <= 65536 or len(frame) != HEADER.size + 4*a*b:
                raise ValueError("invalid_matrix")
            self.transfer += 4*a*b
        else:
            if len(frame) != HEADER.size or a not in self.tensors:
                raise ValueError("invalid_operand")
            x = self.tensors[a]
            rows, cols = x[0]
            if op in (2, 3, 9):
                if b not in self.tensors:
                    raise ValueError("invalid_operand")
                y = self.tensors[b]
                if op == 2:
                    if cols != y[0][0]:
                        raise ValueError("incompatible_product")
                    shape = (rows, y[0][1])
                    self.multiplies += math.prod(shape) * cols
                else:
                    if y[0] not in (x[0], (1, cols)):
                        raise ValueError("invalid_broadcast")
                    shape = x[0]
            elif b or op not in (4, 5, 6, 7, 8, 10, 11):
                raise ValueError("unknown_command")
            elif op == 7:
                self.device.free(x[1])
                del self.tensors[a]
                self.resident -= rows * cols
                return b""
            elif op == 8:
                self.transfer += 4 * rows * cols
                if self.transfer > MAX_TRANSFER:
                    raise ValueError("transfer_limit")
                return self.device.read(x[1], rows * cols)
            else:
                shape = (cols, rows) if op == 6 else x[0]
        n = math.prod(shape)
        if (n > MAX_VALUES or self.resident + n > MAX_RESIDENT or
                self.transfer > MAX_TRANSFER or self.multiplies > MAX_MULTIPLIES):
            raise ValueError("compute_limit")
        address = self.device.compute(op, shape, x, y, frame[HEADER.size:])
        if time.monotonic() >= self.deadline:
            raise TimeoutError("evaluation_expired")
        if op == 2:
            self.cuda_matmuls += 1
        self.tensors[self.count] = (shape, address)
        self.resident += n
        return struct.pack(">I", self.count)
