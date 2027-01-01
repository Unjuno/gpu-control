"""Build-only NVRTC step. No GPU, credentials or repository input."""
import ctypes as c
from pathlib import Path
import sys


def compile_kernels(directory):
    import nvidia.cuda_nvrtc
    root = Path(next(iter(nvidia.cuda_nvrtc.__path__)))
    lib = c.CDLL(str(root / "lib" / "libnvrtc.so.12"))
    source = Path(__file__).with_name("tensor_kernels.cu").read_bytes()
    directory.mkdir()
    for architecture in ("75", "86", "89"):
        prog = c.c_void_p()

        def check(code):
            if code:
                raise RuntimeError(f"NVRTC compilation failed ({code})")

        check(lib.nvrtcCreateProgram(c.byref(prog), source, b"tensor.cu", 0, None, None))
        try:
            option = c.c_char_p(f"--gpu-architecture=sm_{architecture}".encode("ascii"))
            check(lib.nvrtcCompileProgram(prog, 1, c.byref(option)))
            size = c.c_size_t()
            check(lib.nvrtcGetCUBINSize(prog, c.byref(size)))
            if not 4096 <= size.value <= 4 * 1024**2:
                raise RuntimeError("invalid_cubin")
            out = c.create_string_buffer(size.value)
            check(lib.nvrtcGetCUBIN(prog, out))
            if not out.raw.startswith(b"\x7fELF"):
                raise RuntimeError("invalid_cubin")
            (directory / f"sm_{architecture}.cubin").write_bytes(out.raw)
        finally:
            check(lib.nvrtcDestroyProgram(c.byref(prog)))


if __name__ == "__main__":
    compile_kernels(Path(sys.argv[1]))
