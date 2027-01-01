import base64
import shutil

import pytest

from custom_training_sandbox import create_owner_runpod_input_sandbox
import owner_runpod_stage_entrypoint as entrypoint
from owner_runpod_stage_entrypoint import execute
from test_owner_runpod_stage_bridge import fixture


class Volume:
    def with_mount_options(self, **options):
        return options


def request(args, mode='describe'):
    names = ('owner', 'plan_fingerprint', 'saved_plan_json', 'plan', 'stage_binding')
    value = {name: args[name] for name in names}
    value['mode'] = mode
    if mode == 'upload':
        value.update(worker_plan=args['worker_plan'], worker_fingerprint=args['worker_fingerprint'])
    return value


def test_fixed_entrypoint_describes_verified_run_scoped_inputs(tmp_path):
    args = fixture(tmp_path)
    shutil.copytree(args['wheelhouse'], args['objects'] / 'wheelhouse')
    result = execute(request(args), source_root=str(args['objects']))
    assert result['state'] == 'described'
    assert result['metadata']['source']['sha256'] == args['worker_plan']['source_sha256']
    assert result['metadata']['wheelhouse_digest'] == args['worker_plan']['wheelhouse_sha256']
    with pytest.raises(ValueError):
        execute({**request(args), 'owner': 'different'}, source_root=str(args['objects']))
    with pytest.raises(ValueError):
        execute(request(args), key_b64=base64.b64encode(b'x' * 32).decode(), source_root=str(args['objects']))


def test_sandbox_scopes_source_and_limits_network_and_credentials(tmp_path):
    args = fixture(tmp_path)
    def create(*a, **kw):
        return a, kw
    params = dict(app=object(), image=object(), source_volume=Volume(), create=create)
    _, describe = create_owner_runpod_input_sandbox(request(args), **params)
    assert describe['block_network'] is True and 'secrets' not in describe
    assert describe['volumes']['/source-store'] == {'sub_path': '/' + args['plan']['run_id'], 'read_only': True}
    secret = object()
    _, upload = create_owner_runpod_input_sandbox(request(args, 'upload'), stage_secret=secret, **params)
    assert upload['secrets'] == [secret]
    assert upload['outbound_domain_allowlist'] == ['gpu-control-sites.unjuno.chatgpt.site']
    assert 'GPU_CONTROL_RUNPOD_STAGE_KEY_B64' not in upload['env']
    with pytest.raises(ValueError):
        create_owner_runpod_input_sandbox(request(args, 'upload'), **params)
    with pytest.raises(ValueError):
        create_owner_runpod_input_sandbox({**request(args), 'owner': 'different'}, **params)


def test_upload_passes_only_one_run_key_and_does_not_return_it(tmp_path, monkeypatch):
    args = fixture(tmp_path)
    calls = []
    def upload(**kwargs):
        calls.append(kwargs)
        return {'state': 'staged'}
    monkeypatch.setattr(entrypoint, 'stage_owner_runpod_bundle', upload)
    result = execute(request(args, 'upload'), key_b64=base64.b64encode(args['key']).decode(),
        source_root='/private-run')
    assert result == {'state': 'staged'}
    assert calls[0]['key'] == args['key'] and calls[0]['objects'] == '/private-run'
    assert calls[0]['wheelhouse'] == '/private-run/wheelhouse'
    with pytest.raises(ValueError):
        execute(request(args, 'upload'), key_b64='not base64!', source_root='/private-run')
