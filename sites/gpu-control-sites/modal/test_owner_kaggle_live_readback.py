from pathlib import Path
from types import SimpleNamespace

import pytest

from owner_kaggle_live_readback import download_exact_dataset, observe_private_kernel, pull_exact_kernel


RUN = 'a' * 32
KERNEL = 'example/gc-run-' + RUN
DATASET = 'example/gc-source-' + RUN


class Api:
    def __init__(self):
        self.calls = []
        self.private = True
        self.pages = ''
        self.version = 1

    def kernels_list_with_response(self, **kwargs):
        self.calls.append(('list', kwargs))
        return SimpleNamespace(next_page_token=self.pages, kernels=[SimpleNamespace(
            ref=KERNEL, is_private=self.private, current_version_number=self.version)])

    def kernels_status(self, ref):
        self.calls.append(('status', ref))
        return SimpleNamespace(status='running', failure_message='untrusted provider output')

    def dataset_download_files(self, ref, **kwargs):
        self.calls.append(('dataset', ref, kwargs))
        Path(kwargs['path'], 'gc-source-' + RUN + '.zip').write_bytes(b'archive')

    def kernels_pull(self, ref, *, path, metadata, quiet):
        self.calls.append(('pull', ref, path, metadata, quiet))
        assert Path(path).is_file()
        Path(path).write_text('script')
        Path(path).with_name('kernel-metadata.json').write_text('{}')


def test_current_private_kernel_is_bound_to_exact_version():
    api = Api()
    result = observe_private_kernel(api, owner='example', run_id=RUN, version=1)
    assert result['kernel_id'] == KERNEL and result['private'] is True
    assert result['versionNumber'] == 1 and api.calls[-1] == ('status', KERNEL + '/1')
    assert 'failureMessage' not in result


@pytest.mark.parametrize('changed', ['public', 'pages', 'version'])
def test_ambiguous_or_nonprivate_kernel_is_rejected(changed):
    api = Api()
    if changed == 'public': api.private = False
    if changed == 'pages': api.pages = 'next'
    if changed == 'version': api.version = 2
    with pytest.raises(ValueError, match='kernel_identity_unverified'):
        observe_private_kernel(api, owner='example', run_id=RUN, version=1)
    assert all(call[0] != 'status' for call in api.calls)


def test_dataset_download_uses_exact_version_without_unpacking(tmp_path):
    api = Api()
    path = download_exact_dataset(api, owner='example', run_id=RUN, version=2, destination=tmp_path)
    assert path.read_bytes() == b'archive'
    assert api.calls[0][1] == DATASET + '/2'
    assert api.calls[0][2]['unzip'] is False


def test_kernel_pull_forces_reviewed_runner_filename(tmp_path):
    api = Api()
    root = pull_exact_kernel(api, owner='example', run_id=RUN, version=1, destination=tmp_path)
    assert (root / 'runner.py').read_text() == 'script'
    assert api.calls[0][1] == KERNEL + '/1'
    assert api.calls[0][3:] == (True, True)


def test_download_requires_empty_private_staging_directory(tmp_path):
    (tmp_path / 'extra').write_text('data')
    api = Api()
    with pytest.raises(ValueError, match='invalid_readback_directory'):
        pull_exact_kernel(api, owner='example', run_id=RUN, version=1, destination=tmp_path)
    assert api.calls == []
