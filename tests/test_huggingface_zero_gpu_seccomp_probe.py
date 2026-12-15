import importlib.util
from pathlib import Path
from types import SimpleNamespace

path=Path(__file__).parents[1]/'examples/huggingface_zero_gpu_isolation_probe.py'
spec=importlib.util.spec_from_file_location('hf_isolation_seccomp',path)
probe=importlib.util.module_from_spec(spec);spec.loader.exec_module(probe)


def test_seccomp_probe_never_claims_full_isolation(monkeypatch):
    monkeypatch.setattr(probe.sys,'platform','linux')
    monkeypatch.setattr(probe.subprocess,'run',lambda *_args,**_kw:SimpleNamespace(stdout=b'{"state":"enforced"}'))
    assert probe.probe_seccomp_socket()=={'state':'enforced','isolation_verified':False}


def test_seccomp_probe_rejects_untrusted_result_shape(monkeypatch):
    monkeypatch.setattr(probe.sys,'platform','linux')
    monkeypatch.setattr(probe.subprocess,'run',lambda *_args,**_kw:SimpleNamespace(stdout=b'{"state":"enforced","secret":"ignore"}'))
    assert probe.probe_seccomp_socket()=={'state':'unknown','isolation_verified':False}
