import hashlib
import stat
import time
import zipfile

import pytest

from owner_kaggle_archive_verify import verify_dataset_archive, verify_private_dataset_contents


def digests():
    source = hashlib.sha256(b'source').hexdigest()
    wheel = hashlib.sha256(b'wheel').hexdigest()
    return {'source_sha256': source, 'wheelhouse_sha256': hashlib.sha256(wheel.encode()).hexdigest(),
            'deadline': time.monotonic() + 60}


def make_archive(path, extra=None):
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('source.zip', b'source')
        archive.writestr('fixture-1.0-py3-none-any.whl', b'wheel')
        if extra:
            archive.writestr(*extra)


def test_hashes_downloaded_source_and_wheels(tmp_path):
    path = tmp_path / 'dataset.zip'
    make_archive(path)
    result = verify_dataset_archive(path, **digests())
    assert result['wheelhouse_packages'] == 1 and result['wheelhouse_bytes'] == 5
    with pytest.raises(ValueError, match='dataset_content_mismatch'):
        verify_dataset_archive(path, **{**digests(), 'source_sha256': '0' * 64})


def test_hashes_non_archive_extension_and_rejects_both_source_names(tmp_path):
    path=tmp_path/'dataset.zip'
    with zipfile.ZipFile(path,'w') as archive:
        archive.writestr('source.gcbundle',b'source')
        archive.writestr('fixture-1.0-py3-none-any.whl',b'wheel')
    assert verify_dataset_archive(path,**digests())['wheelhouse_packages']==1
    with zipfile.ZipFile(path,'a') as archive:
        archive.writestr('source.zip',b'source')
    with pytest.raises(ValueError,match='invalid_dataset_archive'):
        verify_dataset_archive(path,**digests())


def test_hashes_source_only_dataset_with_empty_wheelhouse(tmp_path):
    path = tmp_path / 'dataset.zip'
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('source.zip', b'source')
    args = {**digests(), 'wheelhouse_sha256': hashlib.sha256(b'').hexdigest()}
    result = verify_dataset_archive(path, **args)
    assert result['wheelhouse_packages'] == 0 and result['wheelhouse_bytes'] == 0


@pytest.mark.parametrize('extra', [('../secret', b'data'), ('nested/extra.whl', b'data'), ('extra.txt', b'data')])
def test_rejects_unexpected_files_and_paths(tmp_path, extra):
    path = tmp_path / 'dataset.zip'
    make_archive(path, extra)
    with pytest.raises(ValueError, match='invalid_dataset_archive'):
        verify_dataset_archive(path, **digests())


def test_rejects_symlinks_and_duplicate_names(tmp_path):
    path = tmp_path / 'dataset.zip'
    link = zipfile.ZipInfo('other-1-py3-none-any.whl')
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    make_archive(path, (link, b'target'))
    with pytest.raises(ValueError, match='invalid_dataset_archive'):
        verify_dataset_archive(path, **digests())
    with pytest.warns(UserWarning):
        make_archive(path, ('source.zip', b'source'))
    with pytest.raises(ValueError, match='invalid_dataset_archive'):
        verify_dataset_archive(path, **digests())


def test_private_version_and_bytes_are_checked_before_and_after_download(tmp_path):
    path = tmp_path / 'dataset.zip'
    make_archive(path)
    calls = []
    def identity(owner, run_id):
        calls.append('identity')
        return {'dataset_id': owner + '/gc-source-' + run_id, 'private': True, 'status': 'ready', 'version': 1}
    def download(reference):
        calls.append(reference)
        return path
    result = verify_private_dataset_contents(owner='example', run_id='a' * 32, version=1,
        verify_private=identity, download_exact=download, **digests())
    assert result['binding_verified'] is True and result['private'] is True
    assert calls == ['identity', 'example/gc-source-' + 'a' * 32 + '/1', 'identity']


def test_privacy_change_during_download_does_not_attest(tmp_path):
    path = tmp_path / 'dataset.zip'
    make_archive(path)
    snapshots = iter([True, False])
    def identity(owner, run_id):
        return {'dataset_id': owner + '/gc-source-' + run_id, 'private': next(snapshots), 'status': 'ready', 'version': 1}
    with pytest.raises(ValueError, match='dataset_not_verified'):
        verify_private_dataset_contents(owner='example', run_id='a' * 32, version=1,
            verify_private=identity, download_exact=lambda _: path, **digests())


def test_expired_deadline_is_rejected(tmp_path):
    path = tmp_path / 'dataset.zip'
    make_archive(path)
    with pytest.raises(TimeoutError, match='dataset_verification_deadline'):
        verify_dataset_archive(path, **{**digests(), 'deadline': time.monotonic() - 1})
