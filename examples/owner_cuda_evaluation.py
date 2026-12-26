"""Evaluate a synthetic linear layer via the CUDA driver. No CPU fallback."""
import ctypes as c
import json
import os
from pathlib import Path
import time

# One block of 256 rows. Each output is the dot product of a row with
# [1, 2, 3, 4]. Values are small enough for exact single precision.
PTX = b""".version 7.0
.target sm_75
.address_size 64
.visible .entry linear(.param .u64 input_ptr, .param .u64 output_ptr) {
    .reg .b32 %i;
    .reg .b64 %base, %dst, %offset;
    .reg .f32 %a, %b, %c, %d;
    ld.param.u64 %base, [input_ptr];
    ld.param.u64 %dst, [output_ptr];
    mov.u32 %i, %tid.x;
    mul.wide.u32 %offset, %i, 16;
    add.u64 %base, %base, %offset;
    ld.global.v4.f32 {%a,%b,%c,%d}, [%base];
    fma.rn.f32 %a, %b, 0f40000000, %a;
    fma.rn.f32 %a, %c, 0f40400000, %a;
    fma.rn.f32 %a, %d, 0f40800000, %a;
    mul.wide.u32 %offset, %i, 4;
    add.u64 %dst, %dst, %offset;
    st.global.f32 [%dst], %a;
    ret;
}
"""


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
        call("cuModuleGetFunction", c.byref(function), module, b"linear")
        inputs = (c.c_float * 1024)(*range(1024))
        outputs = (c.c_float * 256)()
        call("cuMemAlloc_v2", c.byref(src), c.c_size_t(c.sizeof(inputs)))
        call("cuMemAlloc_v2", c.byref(dst), c.c_size_t(c.sizeof(outputs)))
        call("cuMemcpyHtoD_v2", src, inputs, c.c_size_t(c.sizeof(inputs)))
        params = (ptr * 2)(c.addressof(src), c.addressof(dst))
        start = time.monotonic()
        launches = 0
        while launches < 500000 and time.monotonic() - start < 4:
            for _ in range(100):
                call("cuLaunchKernel", function, 1, 1, 1, 256, 1, 1, 0, None, params, None)
            call("cuCtxSynchronize")
            launches += 100
        call("cuMemcpyDtoH_v2", outputs, dst, c.c_size_t(c.sizeof(outputs)))
        if not launches or list(outputs) != [40*i+20 for i in range(256)]:
            raise RuntimeError("linear output mismatch")
        return {"rows": 256, "launches": launches, "output_sum": sum(outputs)}
    finally:
        call("cuCtxDestroy_v2", context)


if __name__ == "__main__":
    destination = Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]) / "metrics.json"
    destination.write_text(json.dumps(evaluate()), encoding="utf-8")
