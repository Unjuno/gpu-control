"""Measure squared distances to a 4D prototype on CUDA. No CPU fallback."""
import ctypes as c
import json
import os
from pathlib import Path
import time

# Each block scores the same sweep of 256 four-dimensional vectors. Values
# and intermediate sums are exactly representable in single precision.
BLOCKS = 256
ROWS = BLOCKS * 256
PTX = b""".version 7.0
.target sm_75
.address_size 64
.visible .entry distances(.param .u64 input_ptr, .param .u64 output_ptr) {
    .reg .b32 %i, %block, %row;
    .reg .b64 %base, %dst, %offset;
    .reg .f32 %a, %b, %c, %d, %sum;
    ld.param.u64 %base, [input_ptr];
    ld.param.u64 %dst, [output_ptr];
    mov.u32 %block, %ctaid.x;
    mov.u32 %row, %tid.x;
    mad.lo.u32 %i, %block, 256, %row;
    mul.wide.u32 %offset, %i, 16;
    add.u64 %base, %base, %offset;
    ld.global.v4.f32 {%a,%b,%c,%d}, [%base];
    sub.f32 %a, %a, 0f3f800000;
    sub.f32 %b, %b, 0f40000000;
    sub.f32 %c, %c, 0f40400000;
    sub.f32 %d, %d, 0f40800000;
    mul.f32 %sum, %a, %a;
    fma.rn.f32 %sum, %b, %b, %sum;
    fma.rn.f32 %sum, %c, %c, %sum;
    fma.rn.f32 %sum, %d, %d, %sum;
    mul.wide.u32 %offset, %i, 4;
    add.u64 %dst, %dst, %offset;
    st.global.f32 [%dst], %sum;
    ret;
}
"""


def checked_metrics(outputs, launches):
    if (not launches or len(outputs) != ROWS or
            any(value != 4 * (i % 256 - 1) ** 2 for i, value in enumerate(outputs))):
        raise RuntimeError("distance output mismatch")
    return {"rows": ROWS, "launches": launches, "mean_squared_distance": sum(outputs)/ROWS}


def evaluate():
    cuda = c.CDLL("libcuda.so.1")
    ptr = c.c_void_p

    def call(name, *args):
        code = getattr(cuda, name)(*args)
        if code:
            raise RuntimeError(f"{name} failed ({code})")

    call("cuInit", 0)
    context, module, function, src, dst = (ptr() for _ in range(5))
    call("cuCtxCreate_v2", c.byref(context), 0, 0)
    try:
        call("cuModuleLoadData", c.byref(module), PTX)
        call("cuModuleGetFunction", c.byref(function), module, b"distances")
        inputs = (c.c_float * (4 * ROWS))(*(i % 256 + j for i in range(ROWS) for j in range(4)))
        outputs = (c.c_float * ROWS)()
        call("cuMemAlloc_v2", c.byref(src), c.c_size_t(c.sizeof(inputs)))
        call("cuMemAlloc_v2", c.byref(dst), c.c_size_t(c.sizeof(outputs)))
        call("cuMemcpyHtoD_v2", src, inputs, c.c_size_t(c.sizeof(inputs)))
        params = (ptr * 2)(c.addressof(src), c.addressof(dst))
        start = time.monotonic()
        launches = 0
        while launches < 500000 and time.monotonic() - start < 4:
            for _ in range(100):
                call("cuLaunchKernel", function, BLOCKS, 1, 1, 256, 1, 1, 0, None, params, None)
            call("cuCtxSynchronize")
            launches += 100
        call("cuMemcpyDtoH_v2", outputs, dst, c.c_size_t(c.sizeof(outputs)))
        return checked_metrics(outputs, launches)
    finally:
        call("cuCtxDestroy_v2", context)


if __name__ == "__main__":
    destination = Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]) / "metrics.json"
    destination.write_text(json.dumps(evaluate()), encoding="utf-8")
