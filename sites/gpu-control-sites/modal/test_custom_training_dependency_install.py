"""Exercise pip against a local hashed wheel without contacting a package index."""
import hashlib
import subprocess
import zipfile

import pytest

from custom_training_job import install_locked_dependencies


def test_offline_install_requires_matching_wheel_hash(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    wheel = wheels / "gpu_control_fixture-1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("gpu_control_fixture/__init__.py", "VALUE = 42\n")
        archive.writestr("gpu_control_fixture-1.0.dist-info/METADATA",
                         "Metadata-Version: 2.1\nName: gpu-control-fixture\nVersion: 1.0\n")
        archive.writestr("gpu_control_fixture-1.0.dist-info/WHEEL",
                         "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        archive.writestr("gpu_control_fixture-1.0.dist-info/RECORD", "")
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    lock = source / "requirements.lock"
    lock.write_text(f"gpu-control-fixture==1.0 --hash=sha256:{digest}\n")
    python = install_locked_dependencies(source, "requirements.lock", wheels, tmp_path / "runtime",
                                         drop_privileges=False)
    result = subprocess.check_output([str(python), "-c", "import gpu_control_fixture; print(gpu_control_fixture.VALUE)"])
    assert result.strip() == b"42"
    lock.write_text(f"gpu-control-fixture==1.0 --hash=sha256:{'0' * 64}\n")
    with pytest.raises(subprocess.CalledProcessError):
        install_locked_dependencies(source, "requirements.lock", wheels, tmp_path / "bad-runtime",
                                    drop_privileges=False)


def test_offline_install_uses_available_budget_without_the_old_90_second_ceiling(tmp_path, monkeypatch):
    source = tmp_path / "source"; source.mkdir()
    (source / "requirements.lock").write_text("fixture==1 --hash=sha256:" + "a" * 64)
    wheels = tmp_path / "wheels"; wheels.mkdir()
    (wheels / "fixture-1-py3-none-any.whl").write_bytes(b"fixture")
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kwargs: calls.append(kwargs["timeout"]))
    install_locked_dependencies(source, "requirements.lock", wheels, tmp_path / "runtime",
                                drop_privileges=False, timeout_seconds=210)
    assert 0 < calls[0] <= 45
    assert 150 < calls[1] <= 180
    calls.clear()
    install_locked_dependencies(source, "requirements.lock", wheels, tmp_path / "runtime2",
                                drop_privileges=False, timeout_seconds=60)
    assert 0 < calls[1] <= 60


def test_kaggle_runtime_does_not_require_ensurepip_and_targets_the_venv(tmp_path,monkeypatch):
    source=tmp_path/'source';source.mkdir()
    (source/'requirements.lock').write_text('fixture==1 --hash=sha256:'+'a'*64+'\n')
    wheels=tmp_path/'wheels';wheels.mkdir()
    (wheels/'fixture-1-py3-none-any.whl').write_bytes(b'fixture')
    calls=[]
    def run(args,**kwargs):
        calls.append((args,kwargs))
        # The code creates a filtered lock inside the venv after construction.
        if args[1:3]==['-m','venv']:
            (tmp_path/'runtime').mkdir()
    monkeypatch.setattr(subprocess,'run',run)
    python=install_locked_dependencies(source,'requirements.lock',wheels,tmp_path/'runtime',drop_privileges=False,
        kaggle_runtime_packages={'torch':'2.11.0+cu130'})
    assert calls[0][0][1:5]==['-m','venv','--system-site-packages','--without-pip']
    install=next(args for args,_ in calls if 'install' in args)
    assert install[1:5]==['-m','pip','--python',str(python)]
    assert '--no-index' in install and '--require-hashes' in install


def test_kaggle_empty_wheelhouse_never_invokes_pip(tmp_path,monkeypatch):
    source=tmp_path/'source';source.mkdir();(source/'requirements.lock').write_text('# provider runtime\n')
    wheels=tmp_path/'wheels';wheels.mkdir();calls=[]
    monkeypatch.setattr(subprocess,'run',lambda args,**kwargs:calls.append(args))
    install_locked_dependencies(source,'requirements.lock',wheels,tmp_path/'runtime',drop_privileges=False,
        kaggle_runtime_packages={'torch':'2.11.0+cu130'})
    assert '--without-pip' in calls[0]
    assert all('install' not in args for args in calls)


def test_declared_pip_runtime_retains_legacy_bootstrap(tmp_path,monkeypatch):
    source=tmp_path/'source';source.mkdir();(source/'requirements.lock').write_text('# provider runtime\n')
    wheels=tmp_path/'wheels';wheels.mkdir();calls=[]
    monkeypatch.setattr(subprocess,'run',lambda args,**kwargs:calls.append(args))
    install_locked_dependencies(source,'requirements.lock',wheels,tmp_path/'runtime',drop_privileges=False,
        kaggle_runtime_packages={'pip':'1.0'})
    assert '--system-site-packages' in calls[0] and '--without-pip' not in calls[0]


def test_kaggle_system_runtime_and_hashed_wheel_install_without_ensurepip(tmp_path):
    source=tmp_path/'source';source.mkdir();wheels=tmp_path/'wheels';wheels.mkdir()
    wheel=wheels/'gpu_control_fixture-1.0-py3-none-any.whl'
    with zipfile.ZipFile(wheel,'w') as archive:
        archive.writestr('gpu_control_fixture/__init__.py','VALUE = 42\n')
        archive.writestr('gpu_control_fixture-1.0.dist-info/METADATA','Metadata-Version: 2.1\nName: gpu-control-fixture\nVersion: 1.0\n')
        archive.writestr('gpu_control_fixture-1.0.dist-info/WHEEL','Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        archive.writestr('gpu_control_fixture-1.0.dist-info/RECORD','')
    digest=hashlib.sha256(wheel.read_bytes()).hexdigest()
    (source/'requirements.lock').write_text(f'gpu-control-fixture==1.0 --hash=sha256:{digest}\n')
    # packaging is installed in the provider/base interpreter in this local
    # test; unlike pip it exercises the external-pip path.
    try:
        version=subprocess.check_output([__import__('sys')._base_executable,'-I','-c',
            'import importlib.metadata as m;print(m.version("packaging"))'],stderr=subprocess.DEVNULL,text=True).strip()
    except subprocess.CalledProcessError:
        pytest.skip('base interpreter lacks a provider package')
    python=install_locked_dependencies(source,'requirements.lock',wheels,tmp_path/'runtime',drop_privileges=False,
        kaggle_runtime_packages={'packaging':version})
    result=subprocess.check_output([str(python),'-c','import gpu_control_fixture; print(gpu_control_fixture.VALUE)'])
    assert result.strip()==b'42'
