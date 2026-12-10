import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

import custom_training_dependencies
from custom_training_dependencies import download_locked_wheels


def test_download_uses_the_manifest_python_abi_and_hash_pinned_wheels(tmp_path):
    wheel = b"wheel-bytes"
    wheel_hash = hashlib.sha256(wheel).hexdigest()
    lock = tmp_path / "requirements.lock"
    lock.write_text(f"demo-package==1.0 --hash=sha256:{wheel_hash}\n", encoding="utf-8")
    destination = tmp_path / "wheelhouse"
    observed = {}

    def run(command, **kwargs):
        observed["command"] = command
        observed["kwargs"] = kwargs
        target = Path(command[command.index("--dest") + 1])
        (target / "demo_package-1.0-py3-none-any.whl").write_bytes(wheel)

    result = download_locked_wheels(lock, destination, python_version="3.11", run=run)
    command = observed["command"]
    assert command[command.index("--python-version") + 1] == "3.11"
    assert command[command.index("--implementation") + 1] == "cp"
    abis = [command[index + 1] for index, value in enumerate(command[:-1]) if value == "--abi"]
    assert abis == ["cp311", "abi3", "none"]
    assert "--only-binary=:all:" in command and "--require-hashes" in command
    assert 0 < observed["kwargs"]["timeout"] <= 220
    assert observed["kwargs"]["preexec_fn"].func is custom_training_dependencies._limit_child_file_size
    assert result["packages"] == 1
    assert result["bytes"] == len(wheel)


def test_downloads_packages_individually_and_cleans_up_on_size_limit(tmp_path, monkeypatch):
    data = {"alpha": b"aaaa", "beta": b"bbbb"}
    lock = tmp_path / "requirements.lock"
    lock.write_text("".join(f"{name}==1.0 --hash=sha256:{hashlib.sha256(content).hexdigest()}\n"
                            for name, content in data.items()), encoding="utf-8")
    calls = []
    def run(command, **kwargs):
        line = Path(command[command.index("-r") + 1]).read_text()
        name = line.split("==", 1)[0]
        calls.append((name, kwargs["preexec_fn"].args[0]))
        Path(command[command.index("--dest") + 1], f"{name}-1.0-py3-none-any.whl").write_bytes(data[name])
    monkeypatch.setattr(custom_training_dependencies, "MAX_WHEELHOUSE_BYTES", 7)
    destination = tmp_path / "wheelhouse"
    with pytest.raises(ValueError, match="training_wheelhouse_too_large"):
        download_locked_wheels(lock, destination, python_version="3.12", run=run)
    assert calls == [("alpha", 7), ("beta", 3)]
    assert not destination.exists()


def test_child_file_limit_stops_an_oversized_write(tmp_path):
    target = tmp_path / "oversized"
    subprocess.run([sys.executable, "-c", "import sys; open(sys.argv[1], 'wb').write(b'x' * 8192)", str(target)],
        preexec_fn=lambda: custom_training_dependencies._limit_child_file_size(1024),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    assert target.stat().st_size <= 1024


def test_download_rejects_a_python_version_outside_the_manifest_contract(tmp_path):
    lock = tmp_path / "requirements.lock"
    lock.write_text("demo-package==1.0 --hash=sha256:" + "a" * 64 + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="training_python_version_invalid"):
        download_locked_wheels(lock, tmp_path / "wheelhouse", python_version="3.10",
                               run=lambda *_args, **_kwargs: pytest.fail("must not invoke pip"))
