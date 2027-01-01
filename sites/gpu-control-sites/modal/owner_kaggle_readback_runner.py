"""Run the fixed readback entrypoint in an isolated credential environment.

Caller must authenticate the owner, bind the account, and run this in a
disposable per-run filesystem with a total quota. It performs provider reads
only. Never supply an executable or a shell command from a user or provider.
"""
import json
import base64
import binascii
import hashlib
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from owner_kaggle_metadata import make_owner_dataset_metadata, make_owner_kaggle_metadata
from owner_kaggle_chunk_readback import validate_chunk_binding
from owner_kaggle_chunk_readback import PAGE_BYTES
from custom_training_plan import validate_output_paths

_ENTRYPOINT = Path(__file__).with_name('owner_kaggle_readback_entrypoint.py')
_TIMEOUT = 190
_MAX_OUTPUT = 8192


def _valid_chunk_result(value, *, owner, run_id, version, runner_sha256, descriptor, offset, max_bytes):
    if (not isinstance(value, dict) or set(value) != {'state', 'chunk', 'kernel_id', 'version',
            'runner_sha256', 'binding_verified', 'private'} or value['state'] != 'succeeded' or
            value['kernel_id'] != f'{owner}/gc-run-{run_id}' or type(value['version']) is not int or
            value['version'] != version or value['runner_sha256'] != runner_sha256 or
            value['binding_verified'] is not True or value['private'] is not True or
            not isinstance(value['chunk'], dict)):
        return False
    chunk = value['chunk']
    required = {'offset', 'data', 'next_offset', 'eof', 'size_bytes', 'sha256', 'integrity'}
    artifact = 'artifact_id' in descriptor
    if set(chunk) != (required | {'artifact_id', 'path'} if artifact else required):
        return False
    end = min(descriptor['size_bytes'], offset + max_bytes)
    if (type(chunk['offset']) is not int or chunk['offset'] != offset or
            type(chunk['next_offset']) is not int or chunk['next_offset'] != end or
            type(chunk['eof']) is not bool or chunk['eof'] != (end == descriptor['size_bytes']) or
            type(chunk['size_bytes']) is not int or chunk['size_bytes'] != descriptor['size_bytes'] or
            chunk['sha256'] != descriptor['sha256'] or
            chunk['integrity'] != 'unverified_until_full_file_sha256_matches' or
            not isinstance(chunk['data'], str) or len(chunk['data']) > 4 * ((max_bytes + 2) // 3) or
            artifact and (chunk['artifact_id'] != descriptor['artifact_id'] or chunk['path'] != descriptor['path'])):
        return False
    try:
        return len(base64.b64decode(chunk['data'], validate=True)) == end - offset
    except (ValueError, UnicodeError, binascii.Error):
        return False


def _valid_output_result(value, *, owner, run_id, version, runner_sha256, artifact_paths, require_checkpoint=True):
    required = {'state', 'gpu_used', 'exit_code', 'checkpoint', 'metrics', 'artifacts', 'output',
                'output_truncated', 'kernel_id', 'version', 'runner_sha256', 'binding_verified', 'private'}
    if (not isinstance(value, dict) or value.get('kaggle_process_sm_observed', True) is not True or
            (set(value) - {'kaggle_process_sm_observed'}) not in (required, required | {'failure_code'}) or
            value.get('state') not in ('completed_gpu_unverified', 'failed') or value.get('gpu_used') is not None or
            value.get('kernel_id') != f'{owner}/gc-run-{run_id}' or type(value.get('version')) is not int or
            value['version'] != version or value.get('runner_sha256') != runner_sha256 or
            value.get('binding_verified') is not True or value.get('private') is not True or
            not (value.get('exit_code') is None or type(value['exit_code']) is int and 0 <= value['exit_code'] <= 255) or
            not isinstance(value.get('output'), str) or type(value.get('output_truncated')) is not bool):
        return False
    try:
        if len(value['output'].encode('utf-8')) > 8192:
            return False
    except UnicodeError:
        return False
    if ('failure_code' in value and (not isinstance(value['failure_code'], str) or
            re.fullmatch(r'[A-Z][A-Z0-9_]{0,127}', value['failure_code']) is None)):
        return False
    def digest(item):
        return isinstance(item, str) and re.fullmatch(r'[a-f0-9]{64}', item) is not None
    checkpoint, metrics, artifacts = value['checkpoint'], value['metrics'], value['artifacts']
    if checkpoint is not None and (not isinstance(checkpoint, dict) or set(checkpoint) != {'filename', 'size_bytes', 'sha256'} or
            checkpoint['filename'] != 'checkpoint.pt' or type(checkpoint['size_bytes']) is not int or
            not 1 <= checkpoint['size_bytes'] <= 1024**3 or not digest(checkpoint['sha256'])):
        return False
    if metrics is not None:
        if (not isinstance(metrics, dict) or set(metrics) != {'filename', 'size_bytes', 'sha256', 'values'} or
                metrics['filename'] != 'metrics.json' or type(metrics['size_bytes']) is not int or
                not 1 <= metrics['size_bytes'] <= 8192 or not digest(metrics['sha256']) or
                not isinstance(metrics['values'], dict) or not 1 <= len(metrics['values']) <= 64):
            return False
        for key, item in metrics['values'].items():
            if (not isinstance(key, str) or re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,63}', key) is None or
                    not (type(item) in (int, float, bool) or isinstance(item, str) and len(item.encode('utf-8')) <= 256) or
                    type(item) is float and not math.isfinite(item)):
                return False
    if not isinstance(artifacts, list) or len(artifacts) > len(artifact_paths):
        return False
    seen = set()
    for item in artifacts:
        if (not isinstance(item, dict) or set(item) != {'artifact_id', 'path', 'size_bytes', 'sha256'} or
                item.get('path') not in artifact_paths or item['path'] in seen or
                item['artifact_id'] != hashlib.sha256(item['path'].encode('utf-8')).hexdigest() or
                type(item['size_bytes']) is not int or not 1 <= item['size_bytes'] <= 256 * 1024**2 or
                not digest(item['sha256'])):
            return False
        seen.add(item['path'])
    if value['state'] == 'completed_gpu_unverified':
        return (type(require_checkpoint) is bool and value['exit_code'] == 0 and
                (checkpoint is not None or not require_checkpoint) and metrics is not None and
                seen == set(artifact_paths) and 'failure_code' not in value)
    return value['exit_code'] != 0 or 'failure_code' in value


def _valid_partial_output_result(value, *, owner, run_id, version, runner_sha256):
    required = {'state','provider_state','metrics','checkpoint_state','checkpoint_reported_size_bytes',
                'checkpoint_reported_sha256',
                'partial_result_reason','gpu_used','kernel_id','version','runner_sha256','binding_verified','private'}
    if (not isinstance(value, dict) or value.get('kaggle_process_sm_observed', True) is not True or
            (set(value) - {'kaggle_process_sm_observed'}) != required or value['state'] != 'cleanup_pending' or
            value['provider_state'] != 'complete' or value['checkpoint_state'] != 'unverified' or
            value['partial_result_reason'] != 'CHECKPOINT_EXCEEDS_READ_LIMIT' or value['gpu_used'] is not None or
            type(value['checkpoint_reported_size_bytes']) is not int or
            not 1 <= value['checkpoint_reported_size_bytes'] <= 1024**3 or
            not isinstance(value['checkpoint_reported_sha256'], str) or
            re.fullmatch(r'[a-f0-9]{64}', value['checkpoint_reported_sha256']) is None or
            value['kernel_id'] != f'{owner}/gc-run-{run_id}' or type(value['version']) is not int or
            value['version'] != version or value['runner_sha256'] != runner_sha256 or
            value['binding_verified'] is not True or value['private'] is not True):
        return False
    metrics = value['metrics']
    if (not isinstance(metrics, dict) or set(metrics) != {'filename','size_bytes','sha256','values'} or
            metrics['filename'] != 'metrics.json' or type(metrics['size_bytes']) is not int or
            not 1 <= metrics['size_bytes'] <= 8192 or not isinstance(metrics['sha256'], str) or
            re.fullmatch(r'[a-f0-9]{64}', metrics['sha256']) is None or
            not isinstance(metrics['values'], dict) or not 1 <= len(metrics['values']) <= 64):
        return False
    for key, item in metrics['values'].items():
        if (not isinstance(key, str) or re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,63}', key) is None or
                not (type(item) in (int,float,bool) or isinstance(item,str) and len(item.encode('utf-8')) <= 256) or
                type(item) is float and not math.isfinite(item)):
            return False
    return True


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


def readback_owner_kaggle(*, operation, trusted_root, owner=None, run_id=None, version=None,
                          source_sha256=None, wheelhouse_sha256=None,
                          runner_sha256=None, accelerator=None, artifact_paths=None,
                          descriptor=None, offset=None, max_bytes=None, timeout_seconds=None, require_checkpoint=True):
    if type(require_checkpoint) is not bool or (operation != 'output' and not require_checkpoint):
        raise ValueError('invalid_readback')
    if timeout_seconds is not None and (operation not in ('chunk', 'page', 'output', 'status', 'release', 'quota', 'kernel_token', 'dataset_discover') or type(timeout_seconds) is not int or
                                        not 1 <= timeout_seconds <= 15):
        raise ValueError('invalid_readback')
    timeout = _TIMEOUT if timeout_seconds is None else timeout_seconds
    if operation in ('quota', 'kernel_token'):
        if (not isinstance(owner, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,49}', owner) is None or
                run_id is not None or version is not None):
            raise ValueError('invalid_readback')
        hashes = ()
    elif operation in ('dataset', 'dataset_discover'):
        make_owner_dataset_metadata(owner, run_id)
        hashes = (source_sha256, wheelhouse_sha256)
        if ((operation == 'dataset' and (type(version) is not int or version < 1)) or
                (operation == 'dataset_discover' and version is not None)):
            raise ValueError('invalid_readback')
    elif operation in ('kernel', 'status', 'release', 'output', 'chunk', 'page'):
        make_owner_kaggle_metadata(owner, run_id, accelerator)
        hashes = (runner_sha256,)
        if type(version) is not int or version != 1:
            raise ValueError('invalid_readback')
        if operation in ('output', 'chunk', 'page'):
            if not isinstance(artifact_paths, list) or any(not isinstance(x, str) for x in artifact_paths):
                raise ValueError('invalid_readback')
            validate_output_paths(['metrics.json', 'checkpoint/checkpoint.pt', *artifact_paths])
        if operation in ('chunk', 'page'):
            validate_chunk_binding(owner=owner, run_id=run_id, version=version, artifact_paths=artifact_paths,
                                   descriptor=descriptor, offset=offset, max_bytes=max_bytes, internal_page=operation == 'page')
    else:
        raise ValueError('invalid_readback')
    if any(not isinstance(item, str) or re.fullmatch(r'[a-f0-9]{64}', item) is None for item in hashes):
        raise ValueError('invalid_readback')
    token = os.environ.get('KAGGLE_API_TOKEN', '')
    if not token or token != token.strip() or any(ch.isspace() for ch in token):
        raise ValueError('kaggle_token_unavailable')
    args = [sys.executable, str(_ENTRYPOINT), operation]
    if operation in ('quota', 'kernel_token'):
        args += ['--owner', owner]
    else:
        args += ['--owner', owner, '--run-id', run_id]
        if version is not None:
            args += ['--version', str(version)]
    if operation in ('quota', 'kernel_token'):
        pass
    elif operation in ('dataset', 'dataset_discover'):
        args += ['--source-sha256', source_sha256, '--wheelhouse-sha256', wheelhouse_sha256]
    else:
        args += ['--runner-sha256', runner_sha256, '--accelerator', accelerator]
        if operation in ('output', 'chunk', 'page'):
            for path in artifact_paths:
                args += ['--artifact-path', path]
        if operation == 'output' and not require_checkpoint:
            args += ['--evaluation-without-checkpoint']
        if operation in ('chunk', 'page'):
            args += ['--descriptor', json.dumps(descriptor, sort_keys=True, separators=(',', ':')),
                     '--offset', str(offset), '--max-bytes', str(max_bytes)]
    env = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'LANG': 'C.UTF-8', 'TZ': 'UTC', 'PYTHONDONTWRITEBYTECODE': '1',
           'KAGGLE_API_TOKEN': token}
    if os.environ.get('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN') == 'true':
        env['GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN'] = 'true'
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
                    deadline = time.monotonic() + timeout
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
                        code = process.wait(timeout=timeout)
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
                max_output = (4 * ((PAGE_BYTES + 2) // 3) + 8192 if operation == 'page'
                              else 65536 if operation in ('output', 'chunk') else _MAX_OUTPUT)
                raw = output.read(max_output + 1)
                if code != 0 or len(raw) > max_output:
                    return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                try:
                    value = json.loads(raw)
                except (ValueError, UnicodeDecodeError):
                    return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                if operation in ('status', 'release') and value == {'state':'error','reason':'KAGGLE_KERNEL_READ_FORBIDDEN'}:
                    return value
                if operation == 'quota':
                    expected = {'state', 'remaining_seconds', 'personal_namespace_verified', 'personal_dataset_scopes_verified'}
                    if (not isinstance(value, dict) or set(value) not in (expected, expected | {'trusted_ephemeral_admin_verified'}) or
                            value['state'] != 'ok' or type(value['remaining_seconds']) is not int or
                            type(value['personal_namespace_verified']) is not bool or
                            type(value['personal_dataset_scopes_verified']) is not bool or
                            ('trusted_ephemeral_admin_verified' in value and
                             (os.environ.get('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN') != 'true' or
                              type(value['trusted_ephemeral_admin_verified']) is not bool or
                              value['trusted_ephemeral_admin_verified'] and not value['personal_namespace_verified'])) or
                            (value['personal_dataset_scopes_verified'] and not value['personal_namespace_verified']) or
                            not 0 <= value['remaining_seconds'] <= 315360000):
                        return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                    return value
                if operation == 'kernel_token':
                    expected = {'state', 'personal_kernel_scopes_verified'}
                    if (not isinstance(value, dict) or set(value) not in (expected, expected | {'trusted_ephemeral_admin_verified'}) or
                            value['state'] != 'ok' or type(value['personal_kernel_scopes_verified']) is not bool or
                            ('trusted_ephemeral_admin_verified' in value and
                             (os.environ.get('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN') != 'true' or
                              type(value['trusted_ephemeral_admin_verified']) is not bool))):
                        return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                    return value
                if operation in ('status', 'release'):
                    keys = {'state', 'provider_state', 'kernel_id', 'version', 'runner_sha256', 'binding_verified', 'private'}
                    if operation == 'release':
                        keys.add('gpu_reservation')
                    valid = (isinstance(value, dict) and set(value) == keys and
                        (operation != 'release' or value.get('gpu_reservation') == 'unknown' or
                         (value.get('provider_state') == 'complete' and value.get('gpu_reservation') in ('none', 'present'))) and
                        value.get('kernel_id') == f'{owner}/gc-run-{run_id}' and type(value.get('version')) is int and
                        value['version'] == version and value.get('runner_sha256') == runner_sha256 and
                        value.get('binding_verified') is True and value.get('private') is True and
                        ((value.get('state') == 'staging' and value.get('provider_state') in ('queued', 'pending')) or
                         (value.get('state') == 'running' and value.get('provider_state') == 'running') or
                         (value.get('state') == 'cleanup_pending' and value.get('provider_state') in ('complete', 'error', 'cancelled'))))
                    return value if valid else {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                if operation in ('chunk', 'page'):
                    try:
                        valid = _valid_chunk_result(value, owner=owner, run_id=run_id, version=version,
                            runner_sha256=runner_sha256, descriptor=descriptor, offset=offset, max_bytes=max_bytes)
                    except (ValueError, UnicodeError, TypeError, KeyError, OverflowError):
                        valid = False
                    return value if valid else {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                if operation == 'output':
                    try:
                        valid = (_valid_partial_output_result(value, owner=owner, run_id=run_id, version=version,
                            runner_sha256=runner_sha256) if isinstance(value, dict) and value.get('state') == 'cleanup_pending'
                            else _valid_output_result(value, owner=owner, run_id=run_id, version=version,
                                runner_sha256=runner_sha256, artifact_paths=artifact_paths, require_checkpoint=require_checkpoint))
                    except (ValueError, UnicodeError, TypeError, KeyError, OverflowError):
                        valid = False
                    return value if valid else {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                expected = ({'state', 'dataset_id', 'private', 'status', 'version', 'binding_verified',
                             'source_sha256', 'wheelhouse_sha256', 'wheelhouse_bytes', 'wheelhouse_packages'}
                            if operation in ('dataset', 'dataset_discover') else
                            {'state', 'kernel_id', 'version', 'dataset_id', 'runner_sha256', 'private', 'binding_verified'})
                if (not isinstance(value, dict) or set(value) != expected or
                        value.get('private') is not True or value.get('binding_verified') is not True or
                        type(value.get('version')) is not int or value['version'] != (1 if operation == 'dataset_discover' else version)):
                    return {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
                if operation in ('dataset', 'dataset_discover'):
                    if (value.get('state') != 'verified' or value.get('status') != 'ready' or
                            value.get('dataset_id') != make_owner_dataset_metadata(owner, run_id)['id'] or
                            value.get('source_sha256') != source_sha256 or value.get('wheelhouse_sha256') != wheelhouse_sha256 or
                            type(value.get('wheelhouse_bytes')) is not int or not 0 <= value['wheelhouse_bytes'] <= 4 * 1024**3 or
                            type(value.get('wheelhouse_packages')) is not int or not 0 <= value['wheelhouse_packages'] <= 128 or
                            ((value['wheelhouse_packages'] == 0) != (value['wheelhouse_bytes'] == 0)) or
                            (value['wheelhouse_packages'] == 0 and wheelhouse_sha256 != hashlib.sha256(b'').hexdigest())):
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
