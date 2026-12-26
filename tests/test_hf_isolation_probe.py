import ctypes
import errno
import importlib.util
from pathlib import Path
from types import SimpleNamespace


path = Path(__file__).resolve().parents[1] / 'examples' / 'huggingface_zero_gpu_isolation_probe.py'
spec = importlib.util.spec_from_file_location('hf_isolation_probe', path)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_probe_never_claims_isolation_on_non_linux(monkeypatch):
    monkeypatch.setattr(probe.sys, 'platform', 'darwin')
    value = probe.probe_landlock()
    assert value['state'] == 'unsupported_platform'
    assert value['isolation_verified'] is False
    assert value['network_isolation_verified'] is False
    assert value['gpu_isolation_verified'] is False


def test_probe_reports_linux_abi_without_claiming_isolation(monkeypatch):
    monkeypatch.setattr(probe.sys, 'platform', 'linux')
    monkeypatch.setattr(probe.platform, 'machine', lambda: 'x86_64')
    class Syscall:
        restype = None
        def __call__(self, *_args):
            return 4
    monkeypatch.setattr(probe.ctypes, 'CDLL', lambda *_a, **_kw: SimpleNamespace(syscall=Syscall()))
    value = probe.probe_landlock()
    assert value['state'] == 'available' and value['landlock_abi'] == 4
    assert value['isolation_verified'] is False


def test_probe_treats_denial_as_unavailable(monkeypatch):
    monkeypatch.setattr(probe.sys, 'platform', 'linux')
    monkeypatch.setattr(probe.platform, 'machine', lambda: 'aarch64')
    class Syscall:
        restype = None
        def __call__(self, *_args):
            ctypes.set_errno(errno.EPERM)
            return -1
    monkeypatch.setattr(probe.ctypes, 'CDLL', lambda *_a, **_kw: SimpleNamespace(syscall=Syscall()))
    value = probe.probe_landlock()
    assert value['state'] == 'denied' and value['landlock_abi'] is None
    assert value['isolation_verified'] is False


def test_filesystem_probe_fails_closed_when_landlock_unavailable(monkeypatch):
    monkeypatch.setattr(probe, 'probe_landlock', lambda: {'state': 'denied'})
    assert probe.probe_landlock_filesystem() == {'state': 'unavailable', 'isolation_verified': False}
