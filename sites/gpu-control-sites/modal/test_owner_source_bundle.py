import hashlib
import io
import subprocess
import zipfile

import pytest

from owner_source_bundle import build_owner_source_bundle


def repository_with_commit(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args], stderr=subprocess.DEVNULL).decode().strip()
    git('init', '-q')
    git('config', 'user.name', 'Test')
    git('config', 'user.email', 'test@example.invalid')
    (repo / 'train.py').write_text('print("first")\n')
    git('add', 'train.py')
    git('commit', '-qm', 'first')
    return repo, git('rev-parse', 'HEAD'), git


def test_bundle_is_deterministic_and_bound_to_immutable_commit(tmp_path):
    repo, commit, git = repository_with_commit(tmp_path)
    (repo / 'train.py').write_text('print("later")\n')
    (repo / 'untracked-secret').write_text('must not enter snapshot')
    git('add', 'train.py')
    git('commit', '-qm', 'later')
    first = build_owner_source_bundle(repo, commit)
    second = build_owner_source_bundle(repo, commit)
    assert first == second
    assert first['sha256'] == hashlib.sha256(first['archive']).hexdigest()
    with zipfile.ZipFile(io.BytesIO(first['archive'])) as bundle:
        assert bundle.namelist() == ['train.py']
        assert bundle.read('train.py') == b'print("first")\n'


def test_bundle_refuses_symlink_and_size_overflow(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    (repo / 'link').symlink_to('train.py')
    git('add', 'link')
    git('commit', '-qm', 'link')
    with pytest.raises(ValueError, match='unsafe_archive_entry'):
        build_owner_source_bundle(repo, git('rev-parse', 'HEAD'))
    with pytest.raises(ValueError, match='source_limit_exceeded'):
        build_owner_source_bundle(repo, git('rev-parse', 'HEAD~1'), max_source_bytes=1)
