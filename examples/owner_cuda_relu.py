"""Score all byte pairs with a two-unit ReLU classifier on one CUDA device."""
import ctypes as c
import json
import os
from pathlib import Path
import time


# One block per y and one thread per x. The two units have weights
# (1, -1) and (-1, 1). Both inputs and all scores are exact in float32.
SIDE = 256
PTX = b""".version 7.0
.target sm_75
.address_size 64
.visible .entry relu(.param .u64 output_ptr) {
    .reg .b32 %x, %y, %i;
    .reg .b64 %dest, %offset;
    .reg .f32 %u, %v, %a, %b, %score;
    mov.u32 %x, %tid.x;
    mov.u32 %y, %ctaid.x;
    cvt.rn.f32.u32 %u, %x;
    cvt.rn.f32.u32 %v, %y;
    sub.f32 %a, %u, %v;
    sub.f32 %b, %v, %u;
    max.f32 %a, %a, 0f00000000;
    max.f32 %b, %b, 0f00000000;
    add.f32 %score, %a, %b;
    mad.lo.u32 %i, %y, 256, %x;
    mul.wide.u32 %offset, %i, 4;
    ld.param.u64 %dest, [output_ptr];
    add.u64 %dest, %dest, %offset;
    st.global.f32 [%dest], %score;
    ret;
}
"""


def checked_metrics(scores, launches):
    # Independent closed form. Check the copy from the device before reporting.
    if (launches < 1 or len(scores) != SIDE * SIDE or
            any(value != abs(i % SIDE - i // SIDE) for i, value in enumerate(scores))):
        raise RuntimeError("ReLU score mismatch")
    return {"rows": len(scores), "positive": sum(value > 64 for value in scores),
            "score_sum": int(sum(scores)), "launches": launches}


def evaluate():
    driver = c.CDLL("libcuda.so.1")

    def call(name, *args):
        status = getattr(driver, name)(*args)
        if status:
            raise RuntimeError(f"{name} failed ({status})")

    call("cuInit", 0)
    ctx, module, fn, dest = (c.c_void_p() for _ in range(4))
    call("cuCtxCreate_v2", c.byref(ctx), 0, 0)
    try:
        call("cuModuleLoadData", c.byref(module), PTX)
        call("cuModuleGetFunction", c.byref(fn), module, b"relu")
        scores = (c.c_float * (SIDE * SIDE))()
        size = c.c_size_t(c.sizeof(scores))
        call("cuMemAlloc_v2", c.byref(dest), size)
        params = (c.c_void_p * 1)(c.addressof(dest))
        # Repeated batches give the external process monitor time to sample.
        # The workload cannot certify device use or release on its own.
        start, launches = time.monotonic(), 0
        while launches < 500000 and time.monotonic() - start < 4:
            for _ in range(100):
                call("cuLaunchKernel", fn, SIDE, 1, 1, SIDE, 1, 1, 0, None, params, None)
            call("cuCtxSynchronize")
            launches += 100
        call("cuMemcpyDtoH_v2", scores, dest, size)
        return checked_metrics(scores, launches)
    finally:
        call("cuCtxDestroy_v2", ctx)


if __name__ == "__main__":
    output = Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]) / "metrics.json"
    output.write_text(json.dumps(evaluate()), encoding="utf-8")
