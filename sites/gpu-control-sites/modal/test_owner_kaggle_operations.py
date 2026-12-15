import shutil
import time
import zipfile
from types import SimpleNamespace

from owner_kaggle_operations import upload_and_verify_owner_dataset, submit_and_verify_owner_kernel
from test_owner_kaggle_submit import args as kernel_args
from test_owner_kaggle_upload import args as dataset_args


def test_dataset_response_contains_independently_verified_binding(tmp_path):
    calls = []
    def runner(argv):
        calls.append(argv)
        return SimpleNamespace(returncode=0)
    def identity(owner, run_id):
        return {'dataset_id': owner + '/gc-source-' + run_id, 'private': True, 'status': 'ready', 'version': 1}
    value = dataset_args(tmp_path, runner, identity)
    archive = tmp_path / 'download.zip'
    with zipfile.ZipFile(archive, 'w') as item:
        item.writestr('source.zip', b'source')
        item.writestr('example-1-py3-none-any.whl', b'wheel')
    inputs = {**value, 'verify_private': value.pop('verify'),
              'download_exact': lambda _: archive, 'deadline': time.monotonic() + 60}
    inputs.pop('verify', None)
    result = upload_and_verify_owner_dataset(**inputs)
    assert result['binding_verified'] is True and result['source_sha256'] == value['source_sha256']
    shutil.rmtree(value['stage'])
    assert upload_and_verify_owner_dataset(**inputs)['binding_verified'] is True
    assert len(calls) == 1


def test_kernel_response_is_read_back_and_bound_before_success(tmp_path):
    calls = []
    def runner(argv):
        calls.append(argv)
        return SimpleNamespace(returncode=0, stdout='Kernel version 1 successfully pushed')
    value = kernel_args(tmp_path, runner)
    provider_copy = tmp_path / 'provider-copy'
    shutil.copytree(value['stage'], provider_copy)
    def observe(_ref):
        return {'kernel_id': 'example/gc-run-' + value['run_id'], 'private': True,
                'versionNumber': 1, 'status': 'running'}
    inputs = {**value, 'observe_exact': observe, 'pull_exact': lambda _: provider_copy}
    result = submit_and_verify_owner_kernel(**inputs)
    assert result['binding_verified'] is True and result['runner_sha256'] == value['runner_sha256']
    shutil.rmtree(value['stage'])
    assert submit_and_verify_owner_kernel(**inputs)['binding_verified'] is True
    assert len(calls) == 1


def test_changed_remote_kernel_stays_uncertain(tmp_path):
    value = kernel_args(tmp_path, lambda _: SimpleNamespace(returncode=0, stdout='Kernel version 1 successfully pushed'))
    provider_copy = tmp_path / 'provider-copy'
    shutil.copytree(value['stage'], provider_copy)
    (provider_copy / 'runner.py').write_text('changed')
    def observe(_ref):
        return {'kernel_id': 'example/gc-run-' + value['run_id'], 'private': True,
                'versionNumber': 1, 'status': 'running'}
    assert submit_and_verify_owner_kernel(**value, observe_exact=observe,
        pull_exact=lambda _: provider_copy)['state'] == 'uncertain'
