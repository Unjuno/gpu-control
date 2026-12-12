"""CPU-only Landlock availability probe; this is not an isolation boundary.

Run only in an owner-controlled diagnostic Space. It reads no repository,
credentials, or user files and does not create a GPU workload. The ABI query
alone does not establish filesystem, network, GPU, or process isolation.
"""
import ctypes
import errno
import os
import platform
import select
import signal
import sys
import tempfile
import json
import subprocess


LANDLOCK_CREATE_RULESET = {'x86_64': 444, 'aarch64': 444}
LANDLOCK_CREATE_RULESET_VERSION = 1
LANDLOCK_ADD_RULE = 445
LANDLOCK_RESTRICT_SELF = 446
_READ = (1 << 2) | (1 << 3)  # READ_FILE | READ_DIR


def probe_seccomp_socket():
    """Check one denied socket syscall in a clean child, not full isolation."""
    if sys.platform != 'linux':
        return {'state':'unavailable','isolation_verified':False}
    source = r'''import ctypes, errno, json, platform, socket
class Filter(ctypes.Structure):
    _fields_=[('code',ctypes.c_ushort),('jt',ctypes.c_ubyte),('jf',ctypes.c_ubyte),('k',ctypes.c_uint)]
class Program(ctypes.Structure):
    _fields_=[('length',ctypes.c_ushort),('filter',ctypes.POINTER(Filter))]
number={'x86_64':41,'aarch64':198}.get(platform.machine().lower())
state='unavailable'
if number is not None:
    ins=(Filter*4)(Filter(0x20,0,0,0),Filter(0x15,0,1,number),
                   Filter(0x06,0,0,0x00050000|errno.EPERM),Filter(0x06,0,0,0x7fff0000))
    program=Program(4,ins);libc=ctypes.CDLL(None,use_errno=True)
    if libc.prctl(38,1,0,0,0)==0 and libc.prctl(22,2,ctypes.byref(program),0,0)==0:
        try:
            sock=socket.socket();sock.close();state='failed'
        except OSError as exc:
            state='enforced' if exc.errno==errno.EPERM else 'failed'
print(json.dumps({'state':state}))'''
    try:
        child=subprocess.run([sys.executable,'-I','-c',source],stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=8,check=True,
            env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','LANG':'C.UTF-8'})
        value=json.loads(child.stdout)
        state=value.get('state') if isinstance(value,dict) and set(value)=={'state'} else 'unknown'
        return {'state':state if state in {'enforced','failed','unavailable'} else 'unknown',
                'isolation_verified':False}
    except (OSError,ValueError,subprocess.SubprocessError):
        return {'state':'unavailable','isolation_verified':False}


def probe_landlock_filesystem():
    """Exercise a read-only rule on dummy files in a disposable child.

    This tests only two filesystem reads. It does not attest process, network,
    GPU or credential isolation, and must never enable provider admission.
    """
    if probe_landlock()['state'] != 'available' or not hasattr(os, 'fork'):
        return {'state': 'unavailable', 'isolation_verified': False}
    with tempfile.TemporaryDirectory(prefix='gpu-control-landlock-') as root:
        allowed = os.path.join(root, 'allowed')
        denied = os.path.join(root, 'denied')
        os.mkdir(allowed, 0o700)
        os.mkdir(denied, 0o700)
        for directory in (allowed, denied):
            with open(os.path.join(directory, 'fixture'), 'wb') as out:
                out.write(b'fixture')
        read_fd, write_fd = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(read_fd)
            result = 'unknown'
            try:
                class Ruleset(ctypes.Structure):
                    _fields_ = [('handled_access_fs', ctypes.c_uint64)]
                class PathRule(ctypes.Structure):
                    _fields_ = [('allowed_access', ctypes.c_uint64), ('parent_fd', ctypes.c_int)]
                libc = ctypes.CDLL(None, use_errno=True)
                libc.syscall.restype = ctypes.c_long
                ruleset = Ruleset(_READ)
                ruleset_fd = libc.syscall(ctypes.c_long(444), ctypes.byref(ruleset), ctypes.sizeof(ruleset), 0)
                if ruleset_fd < 0:
                    raise OSError(ctypes.get_errno(), 'ruleset')
                directory_fd = os.open(allowed, os.O_PATH | os.O_CLOEXEC)
                rule = PathRule(_READ, directory_fd)
                if libc.syscall(ctypes.c_long(LANDLOCK_ADD_RULE), ruleset_fd, 1, ctypes.byref(rule), 0) != 0:
                    raise OSError(ctypes.get_errno(), 'rule')
                if libc.prctl(38, 1, 0, 0, 0) != 0 or libc.syscall(ctypes.c_long(LANDLOCK_RESTRICT_SELF), ruleset_fd, 0) != 0:
                    raise OSError(ctypes.get_errno(), 'restrict')
                os.close(directory_fd)
                os.close(ruleset_fd)
                with open(os.path.join(allowed, 'fixture'), 'rb') as stream:
                    allowed_ok = stream.read() == b'fixture'
                try:
                    with open(os.path.join(denied, 'fixture'), 'rb'):
                        denied_ok = False
                except PermissionError:
                    denied_ok = True
                result = 'enforced' if allowed_ok and denied_ok else 'failed'
            except BaseException:
                result = 'unavailable'
            try:
                os.write(write_fd, result.encode('ascii'))
            finally:
                os._exit(0)
        os.close(write_fd)
        try:
            if not select.select([read_fd], [], [], 5)[0]:
                os.kill(pid, signal.SIGKILL)
                result = 'unknown'
            else:
                result = os.read(read_fd, 32).decode('ascii')
            _, status = os.waitpid(pid, 0)
            if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
                result = 'unknown'
        finally:
            os.close(read_fd)
        return {'state': result if result in {'enforced', 'failed', 'unavailable'} else 'unknown',
                'isolation_verified': False}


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
        button.click(lambda: {**probe_landlock(), 'filesystem_fixture': probe_landlock_filesystem()}, outputs=output)
    demo.launch()


if __name__ == '__main__':
    main()
