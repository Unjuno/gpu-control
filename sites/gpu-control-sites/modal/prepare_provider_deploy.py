"""Prepare an exact-commit provider adapter deployment without local extra files."""
import argparse
import hashlib
import inspect
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

from provider_image_manifest import PROVIDER_IMAGE_FILES

ROOT = Path(__file__).resolve().parent
RELATIVE_ROOT = PurePosixPath('sites/gpu-control-sites/modal')


def prepare_provider_snapshot(commit, destination):
    if not re.fullmatch(r'[0-9a-f]{40}', commit or ''):
        raise ValueError('full_source_commit_required')
    root = Path(subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', '--show-toplevel'], text=True).strip())
    head = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    if head != commit:
        raise ValueError('source_commit_does_not_match_head')
    # The helper and manifest executing locally must be the reviewed versions.
    for name in (Path(__file__).name, 'provider_image_manifest.py'):
        committed = subprocess.check_output(['git', '-C', str(root), 'show', f'{commit}:{RELATIVE_ROOT / name}'])
        if (ROOT / name).read_bytes() != committed:
            raise ValueError('deploy_preflight_has_uncommitted_changes')
    dest = Path(destination) / RELATIVE_ROOT
    digests = {}
    for name in sorted(PROVIDER_IMAGE_FILES):
        part = PurePosixPath(name)
        if part.is_absolute() or not part.parts or any(p in ('', '.', '..') for p in part.parts):
            raise ValueError('invalid_provider_image_path')
        path = RELATIVE_ROOT / part
        info = subprocess.check_output(['git', '-C', str(root), 'ls-tree', commit, '--', str(path)], text=True).strip()
        if not (info.startswith('100644 blob ') or info.startswith('100755 blob ')):
            raise ValueError('provider_image_source_not_regular')
        data = subprocess.check_output(['git', '-C', str(root), 'show', f'{commit}:{path}'])
        if not data or len(data) > 1024 * 1024:
            raise ValueError('provider_image_source_invalid')
        target = dest / part
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        digests[name] = hashlib.sha256(data).hexdigest()
    return dest, digests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--execute', action='store_true', help='Deploy after the separate release gates pass')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='gpu-control-provider-deploy-') as temp:
        source, digests = prepare_provider_snapshot(args.commit, temp)
        print(f'Prepared {len(digests)} committed provider files for {args.commit}', flush=True)
        if not args.execute:
            return
        import modal
        if modal.__version__ != '1.6.4' or 'runtime' not in inspect.signature(modal.Sandbox.create).parameters:
            raise ValueError('provider_deploy_sdk_mismatch')
        workspace = modal.Workspace.from_context()
        workspace.hydrate()
        if workspace.name != 'unjuno':
            raise ValueError('provider_deploy_workspace_mismatch')
        modal.App.lookup('gpu-control-provider-adapter', environment_name='main', create_if_missing=False)
        env = os.environ.copy()
        env['MODAL_IMAGE_BUILDER_VERSION'] = '2026.10'
        subprocess.run([sys.executable, '-m', 'modal', 'deploy', '--env', 'main',
                        str(source / 'provider_adapter.py')], env=env, check=True)


if __name__ == '__main__':
    main()
