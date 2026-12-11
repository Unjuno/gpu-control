"""CPU-only Landlock availability probe; this is not an isolation boundary.

Run only in an owner-controlled diagnostic Space. It reads no repository,
credentials, or user files and does not create a GPU workload. The ABI query
alone does not establish filesystem, network, GPU, or process isolation.
"""
import ctypes
import errno
import platform
import sys


LANDLOCK_CREATE_RULESET = {'x86_64': 444, 'aarch64': 444}
LANDLOCK_CREATE_RULESET_VERSION = 1


def probe_landlock():
    base = {'probe_scope': 'availability_only', 'isolation_verified': False,
            'network_isolation_verified': False, 'gpu_isolation_verified': False}
    if sys.platform != 'linux':
        return {**base, 'state': 'unsupported_platform', 'landlock_abi': None}
    number = LANDLOCK_CREATE_RULESET.get(platform.machine().lower())
    if number is None:
        return {**base, 'state': 'unsupported_architecture', 'landlock_abi': None}
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        libc.syscall.restype = ctypes.c_long
        ctypes.set_errno(0)
        result = libc.syscall(ctypes.c_long(number), ctypes.c_void_p(), ctypes.c_size_t(0),
                              ctypes.c_uint(LANDLOCK_CREATE_RULESET_VERSION))
        if result > 0:
            return {**base, 'state': 'available', 'landlock_abi': int(result)}
        code = ctypes.get_errno()
        state = ('unavailable' if code in (errno.ENOSYS, errno.EOPNOTSUPP) else
                 'denied' if code in (errno.EACCES, errno.EPERM) else 'unknown')
        return {**base, 'state': state, 'landlock_abi': None}
    except (AttributeError, OSError, TypeError, ValueError):
        return {**base, 'state': 'unknown', 'landlock_abi': None}


def main():
    import gradio as gr
    with gr.Blocks() as demo:
        gr.Markdown('# GPU Control — isolation capability diagnostic\n'
                    'CPU-only availability check. It does not run an experiment or prove isolation.')
        button = gr.Button('Check Landlock availability')
        output = gr.JSON()
        button.click(probe_landlock, outputs=output)
    demo.launch()


if __name__ == '__main__':
    main()
