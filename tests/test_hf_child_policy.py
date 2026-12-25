import importlib.util
import platform
import subprocess
import sys
from pathlib import Path

import pytest

POLICY = Path(__file__).resolve().parents[1] / 'workloads/hf-owner/child_policy.py'


def test_rejects_shared_or_aliased_scratch(tmp_path):
    spec = importlib.util.spec_from_file_location('child_policy', POLICY)
    policy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy)
    child = tmp_path / 'scratch'
    child.mkdir()
    alias = tmp_path / 'alias'
    alias.symlink_to(child)
    for pair in [(child, child), (tmp_path, child), (child, tmp_path), (alias, child)]:
        with pytest.raises(ValueError):
            policy._roots(*pair)


def test_rejects_unbounded_or_nonexclusive_scratch(tmp_path):
    import runpy
    slots = runpy.run_path(str(POLICY))['_output_slots']
    scratch = tmp_path/'output'
    scratch.mkdir()
    with pytest.raises(ValueError, match='empty_scratch'):
        slots(scratch)
    original = tmp_path/'other'
    original.touch()
    name = scratch/'metrics.json'
    for make in [lambda: name.symlink_to(original), lambda: name.hardlink_to(original),
                 lambda: name.write_bytes(b'old')]:
        make()
        with pytest.raises(ValueError, match='invalid_scratch_entry'):
            slots(scratch)
        name.unlink()
    for i in range(16):
        (scratch/str(i)).touch()
    assert len(slots(scratch)) == 16
    name.touch()
    with pytest.raises(ValueError, match='invalid_scratch_entry'):
        slots(scratch)


@pytest.mark.skipif(sys.platform != 'linux' or platform.machine() != 'x86_64', reason='Linux x86_64')
def test_restrict_real_disposable_interpreter(tmp_path):
    source, scratch = tmp_path / 'source', tmp_path / 'scratch'
    source.mkdir()
    scratch.mkdir()
    (scratch/'output').touch()
    (scratch/'second').touch()
    (source / 'input').write_bytes(b'fixture')
    private = tmp_path / 'unrelated'
    private.write_bytes(b'private')
    (source / 'alias').symlink_to(private)
    code = """
import os, runpy, socket, sys, errno, resource
policy, source, scratch, private = sys.argv[1:]
guard = runpy.run_path(policy)['restrict_child']
leak = os.open(private, os.O_RDONLY)
guard(source, scratch)
def denied(func, expected):
    try:
        func()
    except OSError as exc:
        assert exc.errno == expected, exc.errno
    else:
        raise AssertionError('unexpected access')
denied(lambda: os.read(leak,1), errno.EBADF)
denied(lambda: open(private,'rb'), errno.EACCES)
denied(lambda: open(source+'/alias','rb'), errno.EACCES)
denied(lambda: open(source+'/input','wb'), errno.EACCES)
denied(lambda: open('/proc/self/environ','rb'), errno.EACCES)
denied(socket.socket, errno.EPERM)
denied(socket.socketpair, errno.EPERM)
denied(lambda: os.kill(os.getpid(),0), errno.EPERM)
for i in range(128):
    denied(lambda: open('other'+str(i),'wb'), errno.EACCES)
denied(lambda: os.open('.',os.O_RDWR|os.O_TMPFILE), errno.EPERM)
denied(lambda: os.mkdir('newdir'), errno.EPERM)
denied(lambda: os.unlink('output'), errno.EPERM)
with open('second','wb') as f:
    os.ftruncate(f.fileno(),32*1024**2)
    denied(lambda: os.ftruncate(f.fileno(),32*1024**2+1), errno.EFBIG)
with open(source+'/input','rb') as f, open('output','wb') as out:
    out.write(f.read())
"""
    subprocess.run([sys.executable, '-I', '-S', '-c', code, str(POLICY), str(source),
                    str(scratch), str(private)], check=True, timeout=10, env={},
                   stdin=subprocess.DEVNULL, capture_output=True)
    assert (scratch / 'output').read_bytes() == b'fixture'
    assert len(list(scratch.iterdir())) == 2
    assert (scratch/'second').stat().st_size == 32 * 1024**2
    assert private.read_bytes() == b'private'


def test_rendered_private_space_fixture():
    rendered = subprocess.check_output(
        [sys.executable, '-I', '-S', str(POLICY.with_name('space_probe.py'))], text=True)
    scope = {}
    exec(compile(rendered, 'space_fixture', 'exec'), scope)
    assert scope['_CPU_FIXTURE'].startswith(POLICY.read_text())
    expected = 'fixture_passed' if sys.platform == 'linux' and platform.machine() == 'x86_64' else 'policy_unavailable'
    assert scope['probe_child_policy']() == {
        'state': expected, 'isolation_verified': False, 'gpu_requested': False}


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux process limits')
def test_worker_cannot_raise_or_relax_inherited_limits():
    code = """
import resource, runpy, sys
limit = runpy.run_path(sys.argv[1])['_limit_resources']
resource.setrlimit(resource.RLIMIT_FSIZE,(4096,8192))
limit()
for name, cap in [('CPU',60),('CORE',0),('AS',1024**3),('NOFILE',64),('FSIZE',4096)]:
    ident = getattr(resource,'RLIMIT_'+name)
    soft, hard = resource.getrlimit(ident)
    assert 0 <= soft == hard <= cap
"""
    subprocess.run([sys.executable,'-I','-S','-c',code,str(POLICY)],env={},timeout=10,check=True)
