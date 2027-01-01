"""Render the fixed CPU-only child policy check for a private Gradio Space."""
from pathlib import Path

_CHILD = """
import socket
source, scratch, private = sys.argv[1:]
fd = os.open(private, os.O_RDONLY)
try:
    restrict_child(source, scratch)
except Exception:
    sys.exit(21)
def denied(operation, expected):
    try:
        operation()
    except OSError as exc:
        if exc.errno == expected:
            return
    sys.exit(22)
denied(lambda: os.read(fd, 1), errno.EBADF)
denied(lambda: open(private, 'rb'), errno.EACCES)
denied(lambda: open(source+'/alias', 'rb'), errno.EACCES)
denied(lambda: open(source+'/input', 'wb'), errno.EACCES)
denied(lambda: open('/proc/self/environ', 'rb'), errno.EACCES)
denied(socket.socket, errno.EPERM)
denied(socket.socketpair, errno.EPERM)
denied(lambda: os.kill(os.getpid(), 0), errno.EPERM)
denied(lambda: open('undeclared', 'wb'), errno.EACCES)
denied(lambda: os.open('.', os.O_TMPFILE | os.O_RDWR), errno.EPERM)
with open(source+'/input', 'rb') as f, open('output', 'wb') as out:
    out.write(f.read())
"""

# The import used by the Space and the standalone diagnostic must exercise
# exactly the same child. Only read the trusted sibling, never repository input.
_CPU_FIXTURE = Path(__file__).with_name('child_policy.py').read_text(encoding='utf-8') + _CHILD


def probe_child_policy():
    import subprocess
    import sys
    import tempfile
    from pathlib import Path
    result = dict(state='unknown', isolation_verified=False, gpu_requested=False)
    try:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            source, scratch, private = root/'source', root/'scratch', root/'private'
            source.mkdir()
            scratch.mkdir()
            (scratch/'output').touch(exist_ok=False)
            private.write_bytes(b'dummy')
            (source/'input').write_bytes(b'fixture')
            (source/'alias').symlink_to(private)
            child = subprocess.run([sys.executable, '-I', '-S', '-c', _CPU_FIXTURE,
                                    str(source), str(scratch), str(private)], cwd=folder, env={},
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=10, check=False)
            if child.returncode == 0 and (scratch/'output').read_bytes() == b'fixture' and private.read_bytes() == b'dummy':
                result['state'] = 'fixture_passed'
            elif child.returncode == 21:
                result['state'] = 'policy_unavailable'
            elif child.returncode == 22:
                result['state'] = 'restriction_failed'
    except (OSError, subprocess.TimeoutExpired):
        pass
    return result


if __name__ == '__main__':
    import inspect
    compile(_CPU_FIXTURE, 'child', 'exec')
    print('_CPU_FIXTURE = ' + repr(_CPU_FIXTURE))
    print(inspect.getsource(probe_child_policy))
