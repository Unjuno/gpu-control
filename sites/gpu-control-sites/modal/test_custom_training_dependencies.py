import hashlib
import io
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from packaging.tags import platform_tags

import custom_training_dependencies as deps


def wheel(name, content, *, tag="py3-none-any", url=None, size=None):
    filename = f"{name}-1.0-{tag}.whl"
    return {"filename": filename, "url": url or f"https://files.pythonhosted.org/packages/{filename}",
            "size": len(content) if size is None else size, "packagetype": "bdist_wheel", "yanked": False,
            "digests": {"sha256": hashlib.sha256(content).hexdigest()}, "requires_python": ">=3.8"}


def lock_for(path, packages):
    path.write_text("".join(f"{name}==1.0 --hash=sha256:{hashlib.sha256(data).hexdigest()}\n"
                            for name, data in packages.items()), encoding="utf-8")


def fake_opener(index, payloads, calls):
    def open_url(request, *, timeout):
        calls.append(request.full_url)
        assert 0 < timeout <= 30
        url = urlsplit(request.full_url)
        if url.hostname == "pypi.org":
            return io.BytesIO(json.dumps({"urls": index}).encode())
        assert url.hostname == "files.pythonhosted.org"
        return io.BytesIO(payloads[Path(url.path).name])
    return open_url


def test_streams_a_locked_compatible_wheel_without_intermediate_copy(tmp_path):
    data = b"wheel bytes"
    lock = tmp_path / "requirements.lock"
    lock_for(lock, {"demo": data})
    item = wheel("demo", data)
    calls = []
    result = deps.download_locked_wheels(lock, tmp_path / "wheels", python_version="3.12",
        open_url=fake_opener([item], {item["filename"]: data}, calls))
    assert result["packages"] == 1 and result["bytes"] == len(data)
    assert (tmp_path / "wheels" / item["filename"]).read_bytes() == data
    assert [urlsplit(url).hostname for url in calls] == ["pypi.org", "files.pythonhosted.org"]
    assert deps._NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.invalid") is None


def test_caller_limit_rejects_large_wheel_before_fetching_its_bytes(tmp_path):
    data = b'wheel bytes'
    lock = tmp_path / 'requirements.lock'
    lock_for(lock, {'demo': data})
    item = wheel('demo', data)
    calls = []
    destination = tmp_path / 'wheels'
    with pytest.raises(ValueError, match='training_wheelhouse_too_large'):
        deps.download_locked_wheels(lock, destination, python_version='3.12',
            max_total_bytes=len(data) - 1, open_url=fake_opener([item], {item['filename']: data}, calls))
    assert len(calls) == 1 and urlsplit(calls[0]).hostname == 'pypi.org'
    assert not destination.exists()


def test_later_package_exceeds_combined_limit_before_any_wheel_download(tmp_path):
    first, later = b'first', b'large package'
    lock = tmp_path / 'requirements.lock'
    lock_for(lock, {'first': first, 'later': later})
    wheels = [wheel('first', first), wheel('later', later)]
    calls = []
    with pytest.raises(ValueError, match='training_wheelhouse_too_large'):
        deps.download_locked_wheels(lock, tmp_path / 'wheels', python_version='3.12',
            max_total_bytes=len(first) + len(later) - 1,
            open_url=fake_opener(wheels, {wheels[0]['filename']: first, wheels[1]['filename']: later}, calls))
    assert [urlsplit(url).hostname for url in calls] == ['pypi.org', 'pypi.org']
    assert not (tmp_path / 'wheels').exists()


def test_all_locked_wheels_are_resolved_before_streaming(tmp_path):
    first, later = b'first', b'second'
    lock = tmp_path / 'requirements.lock'
    lock_for(lock, {'first': first, 'later': later})
    wheels = [wheel('first', first), wheel('later', later)]
    calls = []
    result = deps.download_locked_wheels(lock, tmp_path / 'wheels', python_version='3.12',
        open_url=fake_opener(wheels, {wheels[0]['filename']: first, wheels[1]['filename']: later}, calls))
    assert result['packages'] == 2 and result['bytes'] == len(first) + len(later)
    assert [urlsplit(url).hostname for url in calls] == ['pypi.org', 'pypi.org', 'files.pythonhosted.org', 'files.pythonhosted.org']


def test_empty_wheel_lock_requires_explicit_provider_runtime_mode(tmp_path):
    lock = tmp_path / 'requirements.lock'
    lock.write_text('# provider packages only\n')
    with pytest.raises(ValueError, match='training_lock_empty'):
        deps.validate_hashed_lock(lock)
    assert deps.validate_hashed_lock(lock, allow_empty=True) == {}
    assert deps.validate_kaggle_runtime_packages({'torch': '2.11.0+cu130'}) == {'torch': '2.11.0+cu130'}
    for invalid in ({}, {'Torch': '2'}, {'torch': '>=2'}, {'torch': '2;marker'}):
        with pytest.raises(ValueError, match='invalid_kaggle_runtime_packages'):
            deps.validate_kaggle_runtime_packages(invalid)


def test_matching_provider_package_is_removed_only_from_derived_lock_and_download(tmp_path):
    runtime, extra = b'provider package', b'extra wheel'
    lock = tmp_path / 'requirements.lock'
    lock_for(lock, {'torch': runtime, 'extra': extra})
    original = lock.read_bytes()
    selected = deps.split_kaggle_runtime_lock(lock, {'torch': '1.0'})
    assert 'torch==' not in selected and 'extra==1.0' in selected
    assert lock.read_bytes() == original
    item = wheel('extra', extra); calls = []
    result = deps.download_locked_wheels(lock, tmp_path / 'wheels', python_version='3.12',
        kaggle_runtime_packages={'torch': '1.0'}, allow_empty=True,
        open_url=fake_opener([item], {item['filename']: extra}, calls))
    assert result['packages'] == 1 and result['bytes'] == len(extra)
    assert len(calls) == 2 and all('/torch/' not in url for url in calls)
    with pytest.raises(ValueError, match='kaggle_runtime_lock_version_mismatch'):
        deps.split_kaggle_runtime_lock(lock, {'torch': '2.0'})
    assert lock.read_bytes() == original


def test_chooses_matching_python_abi(tmp_path):
    data = b"same locked content"
    lock = tmp_path / "requirements.lock"
    lock_for(lock, {"demo": data})
    platform = next(platform_tags())
    cp311 = wheel("demo", data, tag=f"cp311-cp311-{platform}")
    cp312 = wheel("demo", data, tag=f"cp312-cp312-{platform}")
    calls = []
    deps.download_locked_wheels(lock, tmp_path / "wheels", python_version="3.11",
        open_url=fake_opener([cp312, cp311], {cp311["filename"]: data}, calls))
    assert calls[-1].endswith(cp311["filename"])


def test_selects_python_313_wheel_for_kaggle_target(tmp_path):
    data = b'locked 313 wheel'
    lock = tmp_path / 'requirements.lock'
    lock_for(lock, {'demo': data})
    platform = next(platform_tags())
    wrong = wheel('demo', data, tag=f'cp312-cp312-{platform}')
    right = wheel('demo', data, tag=f'cp313-cp313-{platform}')
    calls = []
    result = deps.download_locked_wheels(lock, tmp_path / 'wheels', python_version='3.13',
        open_url=fake_opener([wrong, right], {right['filename']: data}, calls))
    assert result['packages'] == 1 and calls[-1].endswith(right['filename'])


@pytest.mark.parametrize("requirement, expected", [
    (">=3.8", True), (">=3.11.5", True), (">=3.12.0", True), ("~=3.12", True), ("==3.12.*", True),
    (">=3.12.1", False), ("<3.12.1", False), ("!=3.12.10", False),
    ("==3.12", False), ("<3.12", False),
])
def test_patch_version_constraints_are_not_guessed(requirement, expected):
    assert deps._supports_entire_python_minor(requirement, "3.12") is expected


@pytest.mark.parametrize("case", ["untrusted_url", "unlocked_hash", "oversize", "wrong_bytes"])
def test_rejects_untrusted_or_oversize_data_and_removes_partial_files(tmp_path, monkeypatch, case):
    data = b"good"
    lock = tmp_path / "requirements.lock"
    lock_for(lock, {"demo": data})
    item = wheel("demo", data)
    if case == "untrusted_url":
        item["url"] = "https://example.invalid/demo.whl"
    if case == "unlocked_hash":
        item["digests"]["sha256"] = "a" * 64
    if case == "oversize":
        monkeypatch.setattr(deps, "MAX_WHEELHOUSE_BYTES", 3)
    payload = b"evil" if case == "wrong_bytes" else data
    calls = []
    destination = tmp_path / "wheels"
    with pytest.raises(ValueError):
        deps.download_locked_wheels(lock, destination, python_version="3.12",
            open_url=fake_opener([item], {item["filename"]: payload}, calls))
    assert not destination.exists()
    if case != "wrong_bytes":
        assert len(calls) == 1


def test_rejects_python_version_outside_manifest_contract(tmp_path):
    lock = tmp_path / "requirements.lock"
    lock_for(lock, {"demo": b"data"})
    with pytest.raises(ValueError, match="training_python_version_invalid"):
        deps.download_locked_wheels(lock, tmp_path / "wheels", python_version="3.10")


def test_slow_stream_is_interrupted_by_total_deadline_and_partial_files_removed(tmp_path):
    data = b"wheel"
    lock = tmp_path / "requirements.lock"
    lock_for(lock, {"demo": data})
    item = wheel("demo", data)
    class SlowStream(io.BytesIO):
        def read(self, size=-1):
            time.sleep(1)
            return super().read(size)
    def open_url(request, *, timeout):
        if urlsplit(request.full_url).hostname == "pypi.org":
            return io.BytesIO(json.dumps({"urls": [item]}).encode())
        return SlowStream(data)
    destination = tmp_path / "wheels"
    start = time.monotonic()
    with pytest.raises(TimeoutError, match="training_download_timeout"):
        deps.download_locked_wheels(lock, destination, python_version="3.12", timeout=0.1, open_url=open_url)
    assert time.monotonic() - start < 0.8
    assert not destination.exists()
