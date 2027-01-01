import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from owner_kaggle_readback_runner import readback_owner_kaggle
from owner_kaggle_readback_runner import _valid_output_result


RUN = 'a' * 32
SHA = 'b' * 64


def inputs(root):
    return dict(operation='kernel', owner='example', run_id=RUN, version=1,
                trusted_root=root, runner_sha256=SHA, accelerator='NvidiaTeslaT4')


def test_kernel_token_worker_accepts_only_bounded_boolean_result(tmp_path, monkeypatch):
    entrypoint = tmp_path / 'scope.py'
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    for value, valid in [({'state':'ok','personal_kernel_scopes_verified':True}, True),
                         ({'state':'ok','personal_kernel_scopes_verified':False}, True),
                         ({'state':'ok','personal_kernel_scopes_verified':'yes'}, False),
                         ({'state':'ok','personal_kernel_scopes_verified':True,'token':'secret'}, False)]:
        entrypoint.write_text(f'import json\nprint(json.dumps({value!r}))\n')
        result = readback_owner_kaggle(operation='kernel_token', owner='example', trusted_root=tmp_path, timeout_seconds=12)
        assert (result == value) is valid


def test_ephemeral_readiness_is_only_accepted_for_opted_in_worker(tmp_path, monkeypatch):
    entrypoint=tmp_path/'scope.py'
    value={'state':'ok','personal_kernel_scopes_verified':False,'trusted_ephemeral_admin_verified':True}
    entrypoint.write_text(f'import json\nprint(json.dumps({value!r}))\n')
    monkeypatch.setenv('KAGGLE_API_TOKEN','fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT',entrypoint)
    monkeypatch.delenv('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN',raising=False)
    result=readback_owner_kaggle(operation='kernel_token',owner='example',trusted_root=tmp_path,timeout_seconds=12)
    assert result['reason']=='PROVIDER_READBACK_FAILED'
    monkeypatch.setenv('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN','true')
    assert readback_owner_kaggle(operation='kernel_token',owner='example',trusted_root=tmp_path,timeout_seconds=12)==value


def test_only_kaggle_token_is_inherited_and_temp_is_removed(tmp_path, monkeypatch):
    entrypoint = tmp_path / 'entry.py'
    result = {'state': 'submitted', 'kernel_id': 'example/gc-run-' + RUN, 'version': 1,
              'dataset_id': 'example/gc-source-' + RUN, 'runner_sha256': SHA,
              'private': True, 'binding_verified': True}
    entrypoint.write_text('import json, os, pathlib\n'
        'pathlib.Path(os.environ["TMPDIR"], "private").write_text("private")\n'
        f'print(json.dumps({result!r}))\n')
    root = tmp_path / 'worker'
    root.mkdir()
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setenv('OTHER_SECRET', 'must-not-inherit')
    monkeypatch.setenv('HTTPS_PROXY', 'http://user:secret@proxy.invalid')
    monkeypatch.setenv('REQUESTS_CA_BUNDLE', '/untrusted/custom.pem')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    original, captured = subprocess.Popen, []
    def record(*args, **kwargs):
        captured.append((args[0], kwargs['env'].copy()))
        return original(*args, **kwargs)
    monkeypatch.setattr('owner_kaggle_readback_runner.subprocess.Popen', record)
    assert readback_owner_kaggle(**inputs(root)) == result
    argv, env = captured[0]
    assert 'fixture-token' not in ' '.join(argv) and env['KAGGLE_API_TOKEN'] == 'fixture-token'
    assert 'OTHER_SECRET' not in env and 'HTTPS_PROXY' not in env and 'REQUESTS_CA_BUNDLE' not in env
    assert env['HOME'] == env['TMPDIR']
    assert not Path(env['TMPDIR']).exists() and list(root.iterdir()) == []


def test_timeout_terminates_child_and_cleans_private_temp(tmp_path, monkeypatch):
    entrypoint = tmp_path / 'slow.py'
    entrypoint.write_text('import os, pathlib, time\n'
        'pathlib.Path(os.environ["TMPDIR"], "private").write_text("private")\n'
        'time.sleep(5)\n')
    root = tmp_path / 'worker'
    root.mkdir()
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    monkeypatch.setattr('owner_kaggle_readback_runner._TIMEOUT', 0.5)
    assert readback_owner_kaggle(**inputs(root))['reason'] == 'PROVIDER_READBACK_TIMEOUT'
    assert list(root.iterdir()) == []


def test_unexpected_or_oversized_output_is_not_returned(tmp_path, monkeypatch):
    entrypoint = tmp_path / 'unexpected.py'
    entrypoint.write_text('print("x" * 9000)\n')
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    assert readback_owner_kaggle(**inputs(tmp_path))['reason'] == 'PROVIDER_READBACK_FAILED'


def test_output_observation_is_run_bound_and_never_claims_gpu(tmp_path, monkeypatch):
    entrypoint = tmp_path / 'output.py'
    result = {'state': 'completed_gpu_unverified', 'gpu_used': None, 'exit_code': 0,
        'checkpoint': {'filename': 'checkpoint.pt', 'size_bytes': 3, 'sha256': SHA},
        'metrics': {'filename': 'metrics.json', 'size_bytes': 3, 'sha256': SHA, 'values': {'loss': 0.5}},
        'artifacts': [], 'output': 'ok', 'output_truncated': False,
        'kernel_id': 'example/gc-run-' + RUN, 'version': 1, 'runner_sha256': SHA,
        'binding_verified': True, 'private': True}
    entrypoint.write_text(f'import json\nprint(json.dumps({result!r}))\n')
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    args = {**inputs(tmp_path), 'operation': 'output', 'artifact_paths': [], 'timeout_seconds': 12}
    assert readback_owner_kaggle(**args) == result
    entrypoint.write_text(f'import json\nprint(json.dumps({{**{result!r}, "gpu_used": True}}))\n')
    assert readback_owner_kaggle(**args)['reason'] == 'PROVIDER_READBACK_FAILED'


def test_internal_page_passes_bounded_subprocess_without_expanding_public_chunk(tmp_path, monkeypatch):
    page = 960 * 1024
    entrypoint = tmp_path / 'page.py'
    entrypoint.write_text('import base64, json\n'
        f'page={page}\n'
        'chunk={"offset":0,"next_offset":page,"eof":True,"data":base64.b64encode(b"x"*page).decode(),'
        f'"size_bytes":page,"sha256":"{SHA}","integrity":"unverified_until_full_file_sha256_matches"}}\n'
        f'print(json.dumps({{"state":"succeeded","kernel_id":"example/gc-run-{RUN}","version":1,'
        f'"runner_sha256":"{SHA}","binding_verified":True,"private":True,"chunk":chunk}}))\n')
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    args = {**inputs(tmp_path), 'operation': 'page', 'artifact_paths': [],
        'descriptor': {'filename': 'checkpoint.pt', 'size_bytes': page, 'sha256': SHA},
        'offset': 0, 'max_bytes': page, 'timeout_seconds': 12}
    assert readback_owner_kaggle(**args)['state'] == 'succeeded'
    with pytest.raises(ValueError):
        readback_owner_kaggle(**{**args, 'operation': 'chunk'})


@pytest.mark.parametrize('change', [
    {'version': True}, {'version': 2}, {'runner_sha256': 'c' * 64}, {'private': False},
    {'kernel_id': 'other/gc-run-' + RUN}, {'gpu_used': True}, {'checkpoint': None},
    {'state': 'succeeded'}, {'output': '\ud800'},
])
def test_invalid_output_observation_never_crosses_boundary(change):
    result = {'state': 'completed_gpu_unverified', 'gpu_used': None, 'exit_code': 0,
        'checkpoint': {'filename': 'checkpoint.pt', 'size_bytes': 3, 'sha256': SHA},
        'metrics': {'filename': 'metrics.json', 'size_bytes': 3, 'sha256': SHA, 'values': {'loss': 0.5}},
        'artifacts': [], 'output': 'ok', 'output_truncated': False,
        'kernel_id': 'example/gc-run-' + RUN, 'version': 1, 'runner_sha256': SHA,
        'binding_verified': True, 'private': True}
    result.update(change)
    assert _valid_output_result(result, owner='example', run_id=RUN, version=1,
                                runner_sha256=SHA, artifact_paths=[]) is False


def test_checkpoint_free_output_requires_explicit_evaluation_binding():
    result = {'state':'completed_gpu_unverified','gpu_used':None,'exit_code':0,'checkpoint':None,
        'metrics':{'filename':'metrics.json','size_bytes':3,'sha256':SHA,'values':{'score':0.5}},
        'artifacts':[],'output':'ok','output_truncated':False,'kernel_id':'example/gc-run-'+RUN,
        'version':1,'runner_sha256':SHA,'binding_verified':True,'private':True}
    common = dict(owner='example',run_id=RUN,version=1,runner_sha256=SHA,artifact_paths=[])
    assert _valid_output_result(result, **common) is False
    assert _valid_output_result(result, **common, require_checkpoint=False) is True


def test_partial_output_never_promotes_gpu_or_checkpoint_evidence():
    from owner_kaggle_readback_runner import _valid_partial_output_result
    value={'state':'cleanup_pending','provider_state':'complete','checkpoint_state':'unverified',
      'checkpoint_reported_size_bytes':100_000_000,'checkpoint_reported_sha256':'b'*64,'partial_result_reason':'CHECKPOINT_EXCEEDS_READ_LIMIT',
      'metrics':{'filename':'metrics.json','size_bytes':3,'sha256':SHA,'values':{'loss':0.5}},
      'gpu_used':None,'kernel_id':'example/gc-run-'+RUN,'version':1,'runner_sha256':SHA,
      'binding_verified':True,'private':True}
    common=dict(owner='example',run_id=RUN,version=1,runner_sha256=SHA)
    assert _valid_partial_output_result(value,**common) is True
    assert _valid_partial_output_result(dict(value, kaggle_process_sm_observed=True), **common) is True
    assert _valid_partial_output_result(dict(value, kaggle_process_sm_observed=1), **common) is False
    for change in ({'gpu_used':True},{'checkpoint_state':'verified'},{'provider_state':'running'},
                   {'private':False},{'checkpoint_reported_size_bytes':True},
                   {'checkpoint_reported_sha256':'not-a-sha256'},{'checkpoint':{'sha256':SHA}}):
        assert _valid_partial_output_result({**value,**change},**common) is False


def test_bound_checkpoint_chunk_crosses_worker_boundary(tmp_path, monkeypatch):
    entrypoint = tmp_path / 'chunk.py'
    descriptor = {'filename': 'checkpoint.pt', 'size_bytes': 3, 'sha256': 'c' * 64}
    result = {'state': 'succeeded', 'kernel_id': 'example/gc-run-' + RUN, 'version': 1,
        'runner_sha256': SHA, 'binding_verified': True, 'private': True,
        'chunk': {'offset': 0, 'data': 'YWJj', 'next_offset': 3, 'eof': True, 'size_bytes': 3,
                  'sha256': descriptor['sha256'], 'integrity': 'unverified_until_full_file_sha256_matches'}}
    entrypoint.write_text(f'import json\nprint(json.dumps({result!r}))\n')
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    args = {**inputs(tmp_path), 'operation': 'chunk', 'artifact_paths': [],
            'descriptor': descriptor, 'offset': 0, 'max_bytes': 3}
    assert readback_owner_kaggle(**args) == result
    result['chunk']['sha256'] = 'd' * 64
    entrypoint.write_text(f'import json\nprint(json.dumps({result!r}))\n')
    assert readback_owner_kaggle(**args)['reason'] == 'PROVIDER_READBACK_FAILED'


def test_status_boundary_rejects_wrong_run_and_never_proves_cleanup(tmp_path, monkeypatch):
    entrypoint = tmp_path / 'status.py'
    value = {'state': 'cleanup_pending', 'provider_state': 'complete', 'kernel_id': 'example/gc-run-' + RUN,
        'version': 1, 'runner_sha256': SHA, 'binding_verified': True, 'private': True}
    entrypoint.write_text(f'import json\nprint(json.dumps({value!r}))\n')
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    args = {**inputs(tmp_path), 'operation': 'status', 'timeout_seconds': 12}
    assert readback_owner_kaggle(**args) == value
    release = {**args, 'operation':'release'}
    assert readback_owner_kaggle(**release)['reason'] == 'PROVIDER_READBACK_FAILED'
    for extra in ({'gpu_reservation':'none'}, {'gpu_reservation':'present'}, {'gpu_reservation':'unknown'},
                  {'gpu_reservation':False}, {'gpu_reservation':'none','private':False},
                  {'gpu_reservation':'none','state':'running','provider_state':'running'},
                  {'gpu_reservation':'none','extra':'unsafe'}):
        payload = {**value, **extra}
        entrypoint.write_text(f'import json\nprint(json.dumps({payload!r}))\n')
        if len(extra) == 1 and type(extra['gpu_reservation']) is str:
            assert readback_owner_kaggle(**release) == payload
        else:
            assert readback_owner_kaggle(**release)['reason'] == 'PROVIDER_READBACK_FAILED'
        assert readback_owner_kaggle(**args)['reason'] == 'PROVIDER_READBACK_FAILED'
    for change in ({'kernel_id': 'other/gc-run-' + RUN}, {'state': 'succeeded'}, {'private': False},
                   {'state': 'running', 'provider_state': 'queued'}):
        entrypoint.write_text(f'import json\nprint(json.dumps({{**{value!r}, **{change!r}}}))\n')
        assert readback_owner_kaggle(**args)['reason'] == 'PROVIDER_READBACK_FAILED'


@pytest.mark.skipif(sys.platform != 'linux' or not all(hasattr(os, name) for name in ('waitid', 'P_PID', 'WEXITED', 'WNOHANG', 'WNOWAIT')),
                    reason='waitid without reaping is unavailable on this platform')
def test_normal_exit_terminates_remaining_process_group(tmp_path, monkeypatch):
    entrypoint, marker = tmp_path / 'parent.py', tmp_path / 'late-marker'
    result = {'state': 'submitted', 'kernel_id': 'example/gc-run-' + RUN, 'version': 1,
              'dataset_id': 'example/gc-source-' + RUN, 'runner_sha256': SHA,
              'private': True, 'binding_verified': True}
    child = f'import time,pathlib; time.sleep(0.7); pathlib.Path({str(marker)!r}).write_text("late")'
    entrypoint.write_text('import json, subprocess, sys\n'
        f'subprocess.Popen([sys.executable, "-c", {child!r}])\n'
        f'print(json.dumps({result!r}))\n')
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    assert readback_owner_kaggle(**inputs(tmp_path)) == result
    time.sleep(1)
    assert not marker.exists()


def test_quota_worker_accepts_only_bounded_integer_and_cleans_temp(tmp_path, monkeypatch):
    entrypoint = tmp_path / 'quota.py'
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'fixture-token')
    monkeypatch.setattr('owner_kaggle_readback_runner._ENTRYPOINT', entrypoint)
    for value, valid in [({'state': 'ok', 'remaining_seconds': 150, 'personal_namespace_verified': True, 'personal_dataset_scopes_verified': True}, True),
                         ({'state': 'ok', 'remaining_seconds': 150, 'personal_namespace_verified': False, 'personal_dataset_scopes_verified': True}, False),
                         ({'state': 'ok', 'remaining_seconds': True}, False),
                         ({'state': 'ok', 'remaining_seconds': -1}, False),
                         ({'state': 'ok', 'remaining_seconds': 150, 'token': 'private'}, False)]:
        entrypoint.write_text(f'import json\nprint(json.dumps({value!r}))\n')
        result = readback_owner_kaggle(operation='quota', owner='example', trusted_root=tmp_path, timeout_seconds=2)
        assert (result.get('state') == 'ok') is valid
        assert 'token' not in result
    with pytest.raises(ValueError):
        readback_owner_kaggle(operation='quota', owner='example', run_id='a' * 32, trusted_root=tmp_path, timeout_seconds=2)
