"""Recover one run's fixed Kaggle source stage without starting it again.

Only an authenticated, budget-reserved caller holding a durable one-shot stage
claim may call start. The caller must reconcile resource cleanup separately.
"""
import hashlib
import json
import os
import re
import stat

from custom_training_backend import _open_owned_file
from custom_training_sandbox import create_owner_kaggle_stage_sandbox
from owner_kaggle_metadata import make_owner_dataset_metadata, make_owner_kaggle_metadata
from owner_kaggle_stage_contract import validate_stage_inputs
from owner_source_bundle import MAX_ARCHIVE_BYTES


def _read_file(root, parts, limit, *, digest=False):
    fd = _open_owned_file(root, parts)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= limit:
            raise ValueError('invalid_kaggle_stage_file')
        result = hashlib.sha256() if digest else bytearray()
        count = 0
        while chunk := stream.read(min(1024 * 1024, limit - count + 1)):
            count += len(chunk)
            if count > limit or count > info.st_size:
                raise ValueError('invalid_kaggle_stage_file')
            result.update(chunk) if digest else result.extend(chunk)
        if count != info.st_size:
            raise ValueError('invalid_kaggle_stage_file')
        return result.hexdigest() if digest else bytes(result)


def read_verified_kaggle_stage(root, plan, account, accelerator):
    """Read the stage marker and verify key files against its bound identities.

    Upload must independently verify the full wheelhouse and the provider's
    privacy and stored bytes. This helper does not certify provider execution.
    """
    validate_stage_inputs(plan, account, accelerator, None)
    directory = plan['run_id'] + '-kaggle'
    marker = json.loads(_read_file(root, [directory, '.gpu-control-kaggle-stage.json'], 8192))
    keys = {'commit', 'source_sha256', 'wheelhouse_sha256', 'dataset_id', 'kernel_id', 'runner_sha256',
            'repository', 'manifest_sha256', 'lock_sha256', 'dependencies_lock', 'entrypoint', 'runtime_seconds'}
    expected = {'commit': plan['commit'], 'repository': plan['repository'],
                'manifest_sha256': plan['manifest_sha256'], 'lock_sha256': plan['lock_sha256'],
                'dependencies_lock': plan['dependencies_lock'], 'entrypoint': plan['command'][1],
                'runtime_seconds': plan['runtime_seconds']}
    if (not isinstance(marker, dict) or set(marker) != keys or
            any(marker[k] != value or type(marker[k]) is not type(value) for k, value in expected.items())):
        raise ValueError('invalid_kaggle_stage_binding')
    for key in ('source_sha256', 'wheelhouse_sha256', 'runner_sha256'):
        if not isinstance(marker[key], str) or re.fullmatch(r'[a-f0-9]{64}', marker[key]) is None:
            raise ValueError('invalid_kaggle_stage_binding')
    dataset = make_owner_dataset_metadata(account, plan['run_id'])
    kernel = make_owner_kaggle_metadata(account, plan['run_id'], accelerator)
    if marker['dataset_id'] != dataset['id'] or marker['kernel_id'] != kernel['id']:
        raise ValueError('invalid_kaggle_stage_binding')
    if (json.loads(_read_file(root, [directory, 'dataset', 'dataset-metadata.json'], 4096)) != dataset or
            json.loads(_read_file(root, [directory, 'kernel', 'kernel-metadata.json'], 8192)) != kernel or
            _read_file(root, [directory, 'dataset', 'source.zip'], MAX_ARCHIVE_BYTES, digest=True) != marker['source_sha256'] or
            _read_file(root, [directory, 'kernel', 'runner.py'], 2 * 1024 * 1024, digest=True) != marker['runner_sha256']):
        raise ValueError('invalid_kaggle_stage_binding')
    return marker


class OwnerKaggleStageBackend:
    def __init__(self, *, app, image, source_volume, checkpoint_volume, create, lookup,
                 reload_source, reload_output, source_root='/source-store'):
        self.app, self.image = app, image
        self.source_volume, self.checkpoint_volume = source_volume, checkpoint_volume
        self.create, self.lookup = create, lookup
        self.reload_source, self.reload_output, self.source_root = reload_source, reload_output, source_root

    def start(self, plan, account, accelerator, source_token, claim):
        validate_stage_inputs(plan, account, accelerator, source_token)
        if not callable(claim) or claim() is not True:
            return {'state': 'uncertain'}
        try:
            create_owner_kaggle_stage_sandbox(plan, account=account, accelerator=accelerator,
                app=self.app, image=self.image, source_volume=self.source_volume,
                checkpoint_volume=self.checkpoint_volume, create=self.create, source_token=source_token)
        except Exception:
            # Creation may have succeeded. Only recover the same named stage.
            return {'state': 'uncertain'}
        return {'state': 'staging'}

    def inspect(self, plan, account, accelerator):
        validate_stage_inputs(plan, account, accelerator, None)
        try:
            stage = self.lookup('owner-kaggle-stage-' + plan['run_id'])
            if stage is None:
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            code = stage.poll()
            if code is None:
                return {'state': 'staging'}
            if type(code) is not int:
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            stopped = None
            try:
                tags, sandbox_id = stage.get_tags(), stage.object_id
                if (isinstance(tags, dict) and tags.get('gpu-control-run') == plan['run_id'] and
                        tags.get('gpu-control-operation') == 'kaggle_source_stage' and
                        tags.get('gpu-control-commit') == plan['commit'] and
                        isinstance(sandbox_id, str) and re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id)):
                    stage.terminate(wait=True)
                    terminal_code = stage.poll()
                    if type(terminal_code) is int and terminal_code == code:
                        stopped = {'sandbox_id':sandbox_id, 'commit':plan['commit'], 'exit_code':terminal_code}
            except Exception:
                pass  # Older or unavailable provider metadata is not stop evidence.
            self.reload_source()
            self.reload_output()
            if code != 0:
                return {'state': 'failed', 'cleanup': 'pending'}
            binding = read_verified_kaggle_stage(self.source_root, plan, account, accelerator)
            return {'state': 'ready', 'binding': binding, 'cleanup': 'pending',
                    **({'stage_stop':stopped} if stopped is not None else {})}
        except Exception:
            return {'state': 'uncertain', 'cleanup': 'unknown'}
