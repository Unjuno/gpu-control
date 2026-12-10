"""Bounded-interface readback using the official Kaggle SDK.

Call only in a credential-isolated trusted worker with a hard process deadline,
memory limit and filesystem quota. These functions perform provider reads; they
do not create, modify or execute a dataset or kernel. Account authorization is
the caller's responsibility. Do not expose SDK exceptions or output to users.
"""
import contextlib
import os
from pathlib import Path

from owner_kaggle_metadata import make_owner_dataset_metadata, make_owner_kaggle_metadata
from provider_runtime.kaggle_bridge import _status_payload


class _DiscardOutput:
    def write(self, value):
        return len(value)

    def flush(self):
        pass


def observe_private_kernel(api, *, owner, run_id, version):
    expected = make_owner_kaggle_metadata(owner, run_id, 'NvidiaTeslaT4')['id']
    if type(version) is not int or version != 1:
        raise ValueError('invalid_kernel_version')
    _owner, slug = expected.split('/')
    response = api.kernels_list_with_response(mine=True, user=owner, search=slug, page_size=100)
    if response is None or getattr(response, 'next_page_token', None):
        raise ValueError('kernel_identity_unverified')
    matches = [item for item in getattr(response, 'kernels', ()) or () if getattr(item, 'ref', None) == expected]
    if (len(matches) != 1 or getattr(matches[0], 'is_private', None) is not True or
            type(getattr(matches[0], 'current_version_number', None)) is not int or
            matches[0].current_version_number != version):
        raise ValueError('kernel_identity_unverified')
    status = _status_payload(api.kernels_status(f'{expected}/{version}'), version=version)
    return {'kernel_id': expected, 'private': True, 'versionNumber': status['versionNumber'],
            'status': status['status']}


def download_exact_dataset(api, *, owner, run_id, version, destination):
    dataset = make_owner_dataset_metadata(owner, run_id)['id']
    if type(version) is not int or version < 1:
        raise ValueError('invalid_dataset_version')
    target = Path(destination)
    if target.is_symlink() or not target.is_dir() or any(target.iterdir()):
        raise ValueError('invalid_readback_directory')
    # redirect_stdout is process-wide; run this helper in a dedicated worker.
    with contextlib.redirect_stdout(_DiscardOutput()):
        api.dataset_download_files(f'{dataset}/{version}', path=str(target), force=True, quiet=True, unzip=False)
    archive = target / (dataset.split('/')[1] + '.zip')
    if archive.is_symlink() or not archive.is_file() or set(target.iterdir()) != {archive}:
        raise ValueError('invalid_dataset_download')
    return archive


def pull_exact_kernel(api, *, owner, run_id, version, destination):
    kernel = make_owner_kaggle_metadata(owner, run_id, 'NvidiaTeslaT4')['id']
    if type(version) is not int or version != 1:
        raise ValueError('invalid_kernel_version')
    target = Path(destination)
    if target.is_symlink() or not target.is_dir() or any(target.iterdir()):
        raise ValueError('invalid_readback_directory')
    # The SDK otherwise derives <kernel-slug>.py and rewrites code_file in
    # metadata. An existing file path asks it to use our reviewed runner name.
    path = target / 'runner.py'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    with contextlib.redirect_stdout(_DiscardOutput()):
        api.kernels_pull(f'{kernel}/{version}', path=str(path), metadata=True, quiet=True)
    if set(target.iterdir()) != {path, target / 'kernel-metadata.json'}:
        raise ValueError('invalid_kernel_download')
    return target
