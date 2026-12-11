import hashlib
import io
import stat
import subprocess
import zipfile

import pytest

from owner_source_bundle import apply_owner_experiment_overlay, build_owner_source_bundle, extract_owner_source_bundle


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


def test_private_experiment_overlay_does_not_modify_commit_and_is_bound_to_bundle(tmp_path):
    repo, commit, git = repository_with_commit(tmp_path)
    overlay={'manifest_json':'{"task":"train"}', 'lock_text':'example==1.0 --hash=sha256:' + 'a' * 64 + '\n'}
    first=build_owner_source_bundle(repo,commit,overlay=overlay)
    assert first == build_owner_source_bundle(repo,commit,overlay=overlay)
    assert git('status','--porcelain') == ''
    with zipfile.ZipFile(io.BytesIO(first['archive'])) as bundle:
        assert bundle.read('.gpu-control/experiment.json').decode() == overlay['manifest_json']
        assert bundle.read('.gpu-control/generated-requirements.lock').decode() == overlay['lock_text']
        assert bundle.read('train.py') == b'print("first")\n'
    changed=build_owner_source_bundle(repo,commit,overlay={**overlay,'manifest_json':'{"task":"evaluate"}'})
    assert changed['sha256'] != first['sha256']
    (repo / '.gpu-control').mkdir(); (repo / '.gpu-control/experiment.json').write_text('existing')
    git('add','.gpu-control'); git('commit','-qm','existing')
    replacement=build_owner_source_bundle(repo,git('rev-parse','HEAD'),overlay=overlay)
    with zipfile.ZipFile(io.BytesIO(replacement['archive'])) as bundle:
        assert bundle.read('.gpu-control/experiment.json').decode() == overlay['manifest_json']
    assert (repo / '.gpu-control/experiment.json').read_text() == 'existing'
    (repo / '.gpu-control/experiment.json').unlink()
    (repo / '.gpu-control/generated-requirements.lock').write_text('existing lock')
    git('add','-A'); git('commit','-qm','existing lock')
    replacement=build_owner_source_bundle(repo,git('rev-parse','HEAD'),overlay=overlay)
    with zipfile.ZipFile(io.BytesIO(replacement['archive'])) as bundle:
        assert bundle.read('.gpu-control/generated-requirements.lock').decode() == overlay['lock_text']
    assert (repo / '.gpu-control/generated-requirements.lock').read_text() == 'existing lock'


def test_overlay_rejects_symlink_and_directory_destinations(tmp_path):
    root=tmp_path/'staged'; root.mkdir(); metadata=root/'.gpu-control'; metadata.mkdir()
    outside=tmp_path/'outside'; outside.write_text('keep')
    manifest=metadata/'experiment.json'; manifest.symlink_to(outside)
    overlay={'manifest_json':'{}','lock_text':'# no additional wheels\n'}
    with pytest.raises(ValueError,match='experiment_overlay_conflict'):
        apply_owner_experiment_overlay(root,overlay)
    assert outside.read_text() == 'keep'
    manifest.unlink(); manifest.mkdir()
    with pytest.raises(ValueError,match='experiment_overlay_conflict'):
        apply_owner_experiment_overlay(root,overlay)


def test_bundle_refuses_symlink_and_size_overflow(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    (repo / 'link').symlink_to('train.py')
    git('add', 'link')
    git('commit', '-qm', 'link')
    with pytest.raises(ValueError, match='unsafe_archive_entry'):
        build_owner_source_bundle(repo, git('rev-parse', 'HEAD'))
    with pytest.raises(ValueError, match='source_limit_exceeded'):
        build_owner_source_bundle(repo, git('rev-parse', 'HEAD~1'), max_source_bytes=1)


def test_bundle_refuses_paths_its_extractor_cannot_safely_accept(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    (repo / 'bad\\name').write_text('x')
    git('add', 'bad\\name')
    git('commit', '-qm', 'unsafe name')
    with pytest.raises(ValueError, match='unsafe_bundle'):
        build_owner_source_bundle(repo, git('rev-parse', 'HEAD'))


def test_extract_verifies_digest_before_writing(tmp_path):
    repo, commit, _ = repository_with_commit(tmp_path)
    bundle = build_owner_source_bundle(repo, commit)
    with pytest.raises(ValueError, match='bundle_digest_mismatch'):
        extract_owner_source_bundle(bundle['archive'], '0' * 64, tmp_path / 'bad')
    assert not (tmp_path / 'bad').exists()
    extract_owner_source_bundle(bundle['archive'], bundle['sha256'], tmp_path / 'out')
    assert (tmp_path / 'out' / 'train.py').read_text() == 'print("first")\n'


@pytest.mark.parametrize('name', ['../escape', '/absolute', 'a/../../escape', 'a\\escape'])
def test_extract_refuses_unsafe_paths(tmp_path, name):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w', compression=zipfile.ZIP_STORED) as bundle:
        bundle.writestr(name, b'x')
    archive = data.getvalue()
    with pytest.raises(ValueError, match='unsafe_bundle'):
        extract_owner_source_bundle(archive, hashlib.sha256(archive).hexdigest(), tmp_path / 'out')
    assert not (tmp_path / 'out').exists()


def test_extract_refuses_symlink_entries(tmp_path):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w', compression=zipfile.ZIP_STORED) as bundle:
        entry = zipfile.ZipInfo('link')
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        bundle.writestr(entry, 'private')
    archive = data.getvalue()
    with pytest.raises(ValueError, match='unsafe_bundle'):
        extract_owner_source_bundle(archive, hashlib.sha256(archive).hexdigest(), tmp_path / 'out')
    assert not (tmp_path / 'out').exists()


def test_extract_removes_partial_output_on_unexpected_reader_error(tmp_path, monkeypatch):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w', compression=zipfile.ZIP_STORED) as bundle:
        bundle.writestr('first', b'private')
        bundle.writestr('second', b'data')
    archive = data.getvalue()
    real_open = zipfile.ZipFile.open
    def broken_open(self, entry, *args, **kwargs):
        if entry.filename == 'second':
            raise RuntimeError('reader failure')
        return real_open(self, entry, *args, **kwargs)
    monkeypatch.setattr(zipfile.ZipFile, 'open', broken_open)
    with pytest.raises(RuntimeError, match='reader failure'):
        extract_owner_source_bundle(archive, hashlib.sha256(archive).hexdigest(), tmp_path / 'out')
    assert not (tmp_path / 'out').exists()
