import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from owner_kaggle_readback_runner import readback_owner_kaggle


RUN = 'a' * 32
SHA = 'b' * 64


def inputs(root):
    return dict(operation='kernel', owner='example', run_id=RUN, version=1,
                trusted_root=root, runner_sha256=SHA, accelerator='NvidiaTeslaT4')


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
