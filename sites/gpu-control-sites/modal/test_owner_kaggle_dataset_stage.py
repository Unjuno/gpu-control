import hashlib
import json
import os

import pytest

from owner_kaggle_dataset_stage import stage_owner_dataset


def test_stages_bound_private_input_files_without_credentials(tmp_path):
    archive = b'source snapshot'
    wheels = tmp_path / 'wheels'
    wheels.mkdir()
    (wheels / 'example-1-py3-none-any.whl').write_bytes(b'wheel')
    wheel_sha = hashlib.sha256(b'wheel').hexdigest()
    wheelhouse_sha = hashlib.sha256(wheel_sha.encode()).hexdigest()
    stage = tmp_path / 'stage'
    stage_owner_dataset(stage, 'owner', 'a' * 32, archive, hashlib.sha256(archive).hexdigest(),
                        wheels, wheelhouse_sha)
    assert (stage / 'source.zip').read_bytes() == archive
    assert (stage / 'example-1-py3-none-any.whl').read_bytes() == b'wheel'
    metadata = json.loads((stage / 'dataset-metadata.json').read_text())
    assert metadata['id'] == 'owner/gc-source-' + 'a' * 32
    assert metadata['licenses'] == [{'name': 'unknown'}]


def test_stages_empty_wheelhouse_with_exact_empty_digest(tmp_path):
    wheels = tmp_path / 'wheels'; wheels.mkdir()
    source = b'source snapshot'
    result = stage_owner_dataset(tmp_path / 'stage', 'owner', 'a' * 32,
        source, hashlib.sha256(source).hexdigest(), wheels, hashlib.sha256(b'').hexdigest())
    assert result['wheelhouse_bytes'] == 0 and result['wheelhouse_packages'] == 0
    assert (tmp_path / 'stage' / 'source.zip').read_bytes() == source


def test_rejects_wrong_wheelhouse_digest_and_removes_stage(tmp_path):
    wheels = tmp_path / 'wheels'
    wheels.mkdir()
    (wheels / 'example-1-py3-none-any.whl').write_bytes(b'wheel')
    stage = tmp_path / 'stage'
    with pytest.raises(ValueError, match='wheelhouse_digest_mismatch'):
        stage_owner_dataset(stage, 'owner', 'a' * 32, b'x', hashlib.sha256(b'x').hexdigest(),
                            wheels, '0' * 64)
    assert not stage.exists()


def test_refuses_symlinked_wheels(tmp_path):
    wheels = tmp_path / 'wheels'
    wheels.mkdir()
    (tmp_path / 'secret').write_bytes(b'secret')
    (wheels / 'example-1-py3-none-any.whl').symlink_to(tmp_path / 'secret')
    with pytest.raises((ValueError, OSError)):
        stage_owner_dataset(tmp_path / 'stage', 'owner', 'a' * 32, b'x', hashlib.sha256(b'x').hexdigest(),
                            wheels, '0' * 64)
    assert not (tmp_path / 'stage').exists()


def test_pins_wheel_directory_if_path_is_replaced(tmp_path, monkeypatch):
    wheels = tmp_path / 'wheels'
    wheels.mkdir()
    name = 'example-1-py3-none-any.whl'
    (wheels / name).write_bytes(b'original')
    digest = hashlib.sha256(hashlib.sha256(b'original').hexdigest().encode()).hexdigest()
    original_listdir = os.listdir
    def replace_after_list(directory):
        result = original_listdir(directory)
        wheels.rename(tmp_path / 'old-wheels')
        wheels.mkdir()
        (wheels / name).write_bytes(b'replacement')
        return result
    monkeypatch.setattr('owner_kaggle_dataset_stage.os.listdir', replace_after_list)
    stage_owner_dataset(tmp_path / 'stage', 'owner', 'a' * 32, b'x', hashlib.sha256(b'x').hexdigest(),
                        wheels, digest)
    assert (tmp_path / 'stage' / name).read_bytes() == b'original'


def test_recovery_transfer_limit_blocks_before_stage_is_saved(tmp_path, monkeypatch):
    monkeypatch.setattr('owner_kaggle_dataset_stage.OWNER_KAGGLE_RECOVERY_MAX_BYTES', 5)
    wheels = tmp_path / 'wheels'
    wheels.mkdir()
    (wheels / 'example-1-py3-none-any.whl').write_bytes(b'wheel')
    digest = hashlib.sha256(hashlib.sha256(b'wheel').hexdigest().encode()).hexdigest()
    stage = tmp_path / 'stage'
    with pytest.raises(ValueError, match='wheelhouse_too_large'):
        stage_owner_dataset(stage, 'owner', 'a' * 32, b'x', hashlib.sha256(b'x').hexdigest(), wheels, digest)
    assert not stage.exists()


def test_plan_bound_limit_covers_source_and_wheels_including_empty_wheelhouse(tmp_path):
    wheels = tmp_path / 'wheels'; wheels.mkdir()
    source = b'source'
    wheel = b'wheel'
    (wheels / 'example-1-py3-none-any.whl').write_bytes(wheel)
    digest = hashlib.sha256(hashlib.sha256(wheel).hexdigest().encode()).hexdigest()
    args = ('owner', 'a' * 32, source, hashlib.sha256(source).hexdigest(), wheels, digest)
    with pytest.raises(ValueError, match='wheelhouse_too_large'):
        stage_owner_dataset(tmp_path / 'too-small', *args, max_dataset_bytes=len(source)+len(wheel)-1)
    assert not (tmp_path / 'too-small').exists()
    stage_owner_dataset(tmp_path / 'exact', *args, max_dataset_bytes=len(source)+len(wheel))
    (wheels / 'example-1-py3-none-any.whl').unlink()
    with pytest.raises(ValueError, match='dataset_recovery_limit_exceeded'):
        stage_owner_dataset(tmp_path / 'empty', 'owner', 'a' * 32, source, hashlib.sha256(source).hexdigest(),
            wheels, hashlib.sha256(b'').hexdigest(), max_dataset_bytes=len(source)-1)
    for bad in (True, 0, 4 * 1024**3 + 64 * 1024**2 + 1):
        with pytest.raises(ValueError, match='invalid_dataset_limit'):
            stage_owner_dataset(tmp_path / 'invalid', *args, max_dataset_bytes=bad)
