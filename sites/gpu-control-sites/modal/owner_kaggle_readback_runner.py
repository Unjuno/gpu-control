"""Run the fixed readback entrypoint in an isolated credential environment.

Caller must authenticate the owner, bind the account, and run this in a
disposable per-run filesystem with a total quota. It performs provider reads
only. Never supply an executable or a shell command from a user or provider.
"""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from owner_kaggle_metadata import make_owner_dataset_metadata, make_owner_kaggle_metadata

_ENTRYPOINT = Path(__file__).with_name('owner_kaggle_readback_entrypoint.py')
_TIMEOUT = 190
_MAX_OUTPUT = 8192


def _stop_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
        return True
    except ProcessLookupError:
        return True
    except OSError:
        # The enclosing disposable process scope must still be torn down.
        try:
            process.kill()
        except OSError:
            pass
        return False


def readback_owner_kaggle(*, operation, owner, run_id, version, trusted_root,
                          source_sha256=None, wheelhouse_sha256=None,
                          runner_sha256=None, accelerator=None):
    if operation == 'dataset':
        make_owner_dataset_metadata(owner, run_id)
        hashes = (source_sha256, wheelhouse_sha256)
        if type(version) is not int or version < 1:
            raise ValueError('invalid_readback')
    elif operation == 'kernel':
        make_owner_kaggle_metadata(owner, run_id, accelerator)
        hashes = (runner_sha256,)
        if type(version) is not int or version != 1:
            raise ValueError('invalid_readback')
    else:
        raise ValueError('invalid_readback')
    if any(not isinstance(item, str) or re.fullmatch(r'[a-f0-9]{64}', item) is None for item in hashes):
        raise ValueError('invalid_readback')
    token = os.environ.get('KAGGLE_API_TOKEN', '')
    if not token or token != token.strip() or any(ch.isspace() for ch in token):
        raise ValueError('kaggle_token_unavailable')
    args = [sys.executable, str(_ENTRYPOINT), operation, '--owner', owner, '--run-id', run_id,
            '--version', str(version)]
    if operation == 'dataset':
        args += ['--source-sha256', source_sha256, '--wheelhouse-sha256', wheelhouse_sha256]
    else:
        args += ['--runner-sha256', runner_sha256, '--accelerator', accelerator]
    env = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'LANG': 'C.UTF-8', 'TZ': 'UTC',
           'KAGGLE_API_TOKEN': token}
    with tempfile.TemporaryDirectory(prefix='gpu-control-readback-', dir=trusted_root) as temporary:
        env['HOME'] = env['TMPDIR'] = temporary
        # File-backed stdout avoids a deadlocked pipe. The outer filesystem
        # quota bounds unexpected native output; the result itself is capped.
        with tempfile.TemporaryFile(dir=temporary) as output:
            process = subprocess.Popen(args, env=env, cwd=temporary, stdin=subprocess.DEVNULL,
                stdout=output, stderr=subprocess.DEVNULL, start_new_session=True)
            reaped = False
            try:
                if sys.platform == 'linux' and all(hasattr(os, name) for name in ('waitid', 'P_PID', 'WEXITED', 'WNOHANG', 'WNOWAIT')):
                    deadline = time.monotonic() + _TIMEOUT
                    while True:
                        # Observe without reaping: the unreaped leader reserves
                        # its PID until the process group has been terminated.
                        observed = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                        timed_out = time.monotonic() >= deadline
                        if observed is not None or timed_out:
                            group_stopped = _stop_group(process)
                            try:
                                code = process.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                reaped = True  # Caller must dispose the entire worker scope.
                                return {'state': 'error', 'reason': 'PROVIDER_READBACK_CLEANUP_UNCONFIRMED'}
                            reaped = True
                            if not group_stopped:
                                return {'state': 'error', 'reason': 'PROVIDER_READBACK_CLEANUP_UNCONFIRMED'}
                            if observed is None:
                                return {'state': 'error', 'reason': 'PROVIDER_READBACK_TIMEOUT'}
                            break
                        time.sleep(min(0.05, max(0, deadline - time.monotonic())))
                else:
                    # Some local Python builds lack waitid/WNOWAIT. The caller
                    # must dispose the entire worker filesystem/process scope.
                    try:
                        code = process.wait(timeout=_TIMEOUT)
                        reaped = True
                    except subprocess.TimeoutExpired:
                        group_stopped = _stop_group(process)
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            reaped = True  # Caller must dispose the entire worker scope.
                            return {'state': 'error', 'reason': 'PROVIDER_READBACK_CLEANUP_UNCONFIRMED'}
                        reaped = True
                        return {'state': 'error', 'reason': 'PROVIDER_READBACK_TIMEOUT' if group_stopped
                                else 'PROVIDER_READBACK_CLEANUP_UNCONFIRMED'}
                output.seek(0)
                raw = output.read(_MAX_OUTPUT + 1)
                if code != 0 or len(raw) > _MAX_OUTPUT:
                    return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                try:
                    value = json.loads(raw)
                except (ValueError, UnicodeDecodeError):
                    return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                expected = ({'state', 'dataset_id', 'private', 'status', 'version', 'binding_verified',
                             'source_sha256', 'wheelhouse_sha256', 'wheelhouse_bytes', 'wheelhouse_packages'}
                            if operation == 'dataset' else
                            {'state', 'kernel_id', 'version', 'dataset_id', 'runner_sha256', 'private', 'binding_verified'})
                if (not isinstance(value, dict) or set(value) != expected or
                        value.get('private') is not True or value.get('binding_verified') is not True or
                        type(value.get('version')) is not int or value['version'] != version):
                    return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                if operation == 'dataset':
                    if (value.get('state') != 'verified' or value.get('status') != 'ready' or
                            value.get('dataset_id') != make_owner_dataset_metadata(owner, run_id)['id'] or
                            value.get('source_sha256') != source_sha256 or value.get('wheelhouse_sha256') != wheelhouse_sha256 or
                            type(value.get('wheelhouse_bytes')) is not int or not 1 <= value['wheelhouse_bytes'] <= 4 * 1024**3 or
                            type(value.get('wheelhouse_packages')) is not int or not 1 <= value['wheelhouse_packages'] <= 128):
                        return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                elif (value.get('state') != 'submitted' or
                      value.get('kernel_id') != make_owner_kaggle_metadata(owner, run_id, accelerator)['id'] or
                      value.get('dataset_id') != make_owner_dataset_metadata(owner, run_id)['id'] or
                      value.get('runner_sha256') != runner_sha256):
                    return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                return value
            finally:
                if not reaped:
                    _stop_group(process)
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass  # Caller must dispose the entire worker scope.
