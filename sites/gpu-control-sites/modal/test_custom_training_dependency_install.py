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
