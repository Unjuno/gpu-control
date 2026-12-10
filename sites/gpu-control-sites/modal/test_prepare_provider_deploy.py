from pathlib import Path
import subprocess

import pytest
import prepare_provider_deploy as deploy
from provider_image_manifest import PROVIDER_IMAGE_FILES


def test_snapshot_contains_only_committed_regular_allowlisted_files(tmp_path, monkeypatch):
    repo = tmp_path / 'repo'
    root = repo / 'sites/gpu-control-sites/modal'
    root.mkdir(parents=True)
    for name in PROVIDER_IMAGE_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('reviewed content\n')
    for name in ('prepare_provider_deploy.py', 'provider_image_manifest.py'):
        (root / name).write_bytes((Path(deploy.__file__).parent / name).read_bytes())
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                    'commit', '-qm', 'fixture'], check=True)
    commit = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
    monkeypatch.setattr(deploy, 'ROOT', root)
    monkeypatch.setattr(deploy, '__file__', str(root / 'prepare_provider_deploy.py'))
    (root / '.env').write_text('untracked secret')
    (root / 'provider_adapter.py').unlink()
    (root / 'provider_adapter.py').symlink_to(root / '.env')
    snapshot, digests = deploy.prepare_provider_snapshot(commit, tmp_path / 'snapshot')
    assert (snapshot / 'provider_adapter.py').read_text() == 'reviewed content\n'
    assert not (snapshot / 'provider_adapter.py').is_symlink()
    assert not (snapshot / '.env').exists()
    assert set(digests) == PROVIDER_IMAGE_FILES
    (root / 'provider_image_manifest.py').write_text('modified')
    with pytest.raises(ValueError, match='deploy_preflight_has_uncommitted_changes'):
        deploy.prepare_provider_snapshot(commit, tmp_path / 'second')
