import hashlib
import json
import shutil
from types import SimpleNamespace

import pytest

from owner_kaggle_metadata import make_owner_dataset_metadata
from owner_kaggle_upload import upload_owner_dataset


class Store:
    def __init__(self):
        self.values = {}

    def put(self, key, value, skip_if_exists=False):
        if skip_if_exists and key in self.values:
            return False
        self.values[key] = value
        return True

    def get(self, key):
        return self.values.get(key)


def args(tmp_path, runner, verify):
    stage = tmp_path / 'stage'
    stage.mkdir()
    (stage / 'source.zip').write_bytes(b'source')
    (stage / 'example-1-py3-none-any.whl').write_bytes(b'wheel')
    (stage / 'dataset-metadata.json').write_text(json.dumps(make_owner_dataset_metadata('owner', 'a' * 32)))
    wheel_hash = hashlib.sha256(b'wheel').hexdigest()
    return dict(owner='owner', run_id='a' * 32, fingerprint='b' * 64,
                source_sha256=hashlib.sha256(b'source').hexdigest(),
                wheelhouse_sha256=hashlib.sha256(wheel_hash.encode()).hexdigest(), stage=stage,
                store=Store(), runner=runner, verify=verify)


def test_upload_is_single_shot_and_requires_private_ready_version(tmp_path):
    calls = []
    def runner(argv):
        calls.append(argv)
        return SimpleNamespace(returncode=0)
    def verify(owner, run_id):
        return {'dataset_id': owner + '/gc-source-' + run_id, 'private': True,
                'status': 'ready', 'version': 1}
    inputs = args(tmp_path, runner, verify)
    first = upload_owner_dataset(**inputs)
    assert first['state'] == 'verified'
    shutil.rmtree(inputs['stage'])
    assert upload_owner_dataset(**inputs) == first
    assert len(calls) == 1 and '--public' not in calls[0]


@pytest.mark.parametrize('mode', ['exception', 'failure'])
def test_ambiguous_upload_is_never_retried(tmp_path, mode):
    calls = []
    def runner(argv):
        calls.append(argv)
        if mode == 'exception':
            raise TimeoutError()
        return SimpleNamespace(returncode=1)
    inputs = args(tmp_path, runner, lambda *_: pytest.fail('cannot trust an ambiguous upload'))
    assert upload_owner_dataset(**inputs)['state'] == 'uncertain'
    assert upload_owner_dataset(**inputs)['state'] == 'uncertain'
    assert len(calls) == 1


def test_public_or_changing_dataset_version_never_proceeds(tmp_path):
    observed = {'dataset_id': 'owner/gc-source-' + 'a' * 32, 'private': False,
                'status': 'ready', 'version': 1}
    inputs = args(tmp_path, lambda _: SimpleNamespace(returncode=0), lambda *_: dict(observed))
    assert upload_owner_dataset(**inputs)['state'] == 'verification_pending'
    observed['private'] = True
    assert upload_owner_dataset(**inputs)['state'] == 'verified'
    observed['version'] = 2
    assert upload_owner_dataset(**inputs)['state'] == 'uncertain'


def test_changed_source_or_plan_cannot_reuse_claim(tmp_path):
    inputs = args(tmp_path, lambda _: SimpleNamespace(returncode=1), lambda *_: None)
    assert upload_owner_dataset(**inputs)['state'] == 'uncertain'
    with pytest.raises(ValueError, match='upload_identity_conflict'):
        upload_owner_dataset(**{**inputs, 'fingerprint': 'c' * 64})
    shutil.rmtree(inputs['stage'])
    assert upload_owner_dataset(**inputs)['state'] == 'uncertain'


def test_unknown_file_never_reaches_upload(tmp_path):
    calls = []
    inputs = args(tmp_path, lambda argv: calls.append(argv), lambda *_: None)
    (inputs['stage'] / 'extra.txt').write_text('private data')
    assert upload_owner_dataset(**inputs)['state'] == 'blocked'
    assert upload_owner_dataset(**inputs)['state'] == 'blocked'
    assert calls == []


def test_upload_without_isolated_worker_fails_before_claim(tmp_path):
    inputs = args(tmp_path, None, lambda *_: None)
    with pytest.raises(ValueError, match='upload_isolation_unavailable'):
        upload_owner_dataset(**inputs)
    assert not inputs['store'].values


def test_ambiguous_upload_can_recover_without_worker_or_stage(tmp_path):
    calls = []
    inputs = args(tmp_path, lambda argv: calls.append(argv) or SimpleNamespace(returncode=1), lambda *_: None)
    assert upload_owner_dataset(**inputs)['state'] == 'uncertain'
    shutil.rmtree(inputs['stage'])
    inputs['runner'] = None
    assert upload_owner_dataset(**inputs)['state'] == 'uncertain'
    assert len(calls) == 1


def test_legacy_stage_over_recovery_limit_is_blocked_before_send(tmp_path, monkeypatch):
    monkeypatch.setattr('owner_kaggle_upload.OWNER_KAGGLE_RECOVERY_MAX_BYTES', 10)
    calls = []
    inputs = args(tmp_path, lambda argv: calls.append(argv), lambda *_: None)
    assert upload_owner_dataset(**inputs)['state'] == 'blocked'
    assert upload_owner_dataset(**inputs)['state'] == 'blocked'
    assert not calls
