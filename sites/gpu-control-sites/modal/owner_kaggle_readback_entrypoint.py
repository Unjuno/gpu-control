"""Dedicated bounded process for read-only Kaggle owner-run verification.

The parent must authenticate the owner, bind the Kaggle account to the plan,
provide only the Kaggle credential, enforce a hard wall timeout, and discard
stderr. This process never submits, modifies or executes provider resources.
"""
import argparse
import contextlib
from datetime import timedelta
import json
import os
import re
import resource
import signal
import tempfile
import time
from pathlib import Path

from custom_training_plan import validate_output_paths
from owner_kaggle_archive_verify import MAX_DATASET_ZIP_BYTES, verify_private_dataset_contents
from owner_kaggle_chunk_readback import read_owner_kaggle_chunk, validate_chunk_binding
from owner_kaggle_chunk_readback import PAGE_BYTES
from owner_kaggle_kernel_verify import verify_private_kernel_contents
from owner_kaggle_live_readback import KernelReadForbidden, _DiscardOutput, download_exact_dataset, observe_private_kernel, pull_exact_kernel, verify_dataset_streamed
from owner_kaggle_metadata import make_owner_dataset_metadata, make_owner_kaggle_metadata
from owner_kaggle_output_readback import read_owner_kaggle_output_streamed
from owner_kaggle_provider import verify_private_dataset
from owner_kaggle_token_guard import (DATASET_WRITE_SCOPES, KERNEL_WRITE_SCOPES, active_personal_token,
                                     is_trusted_ephemeral_admin)


def _personal_ephemeral_admin(api, owner):
    """Recognize the broad temporary role only inside a fixed trusted worker."""
    try:
        from kagglesdk.security.types.oauth_service import IntrospectTokenRequest
        config = api.config_values
        if (api._authenticated is not True or config.get('auth_method') != 'ACCESS_TOKEN' or
                config.get('username') != owner or not isinstance(config.get('token'), str)):
            return False
        request = IntrospectTokenRequest()
        request.token = config['token']
        with api.build_kaggle_client() as client:
            response = client.security.oauth_client.introspect_token(request)
        return is_trusted_ephemeral_admin(response, owner)
    except Exception:
        return False


def _authorized_readback_token(api, owner):
    return (_read_only_personal_scopes(api, owner) or
            os.environ.get('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN') == 'true' and
            _personal_ephemeral_admin(api, owner))


def _authorized_personal_scopes(api, owner, required=DATASET_WRITE_SCOPES):
    # New resources have no numeric ID yet. Require explicit wildcard
    # permissions; do not infer permissions from roles or partial scopes.
    try:
        from kagglesdk.security.types.oauth_service import IntrospectTokenRequest
        config = api.config_values
        if (api._authenticated is not True or config.get('auth_method') != 'ACCESS_TOKEN' or
                config.get('username') != owner or not isinstance(config.get('token'), str)):
            return False
        request = IntrospectTokenRequest()
        request.token = config['token']
        with api.build_kaggle_client() as client:
            response = client.security.oauth_client.introspect_token(request)
        scope = response.scope
        if (not active_personal_token(response) or response.username != owner or
                not isinstance(scope, str) or not 1 <= len(scope) <= 8192):
            return False
        scopes = scope.split()
        if not scopes or any(re.fullmatch(r'[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)?:(?:\*|[0-9]+)', item) is None
                             for item in scopes):
            return False
        return len(scopes) == len(required) and set(scopes) == required
    except Exception:
        return False


def _read_only_personal_scopes(api, owner):
    """Reject broad roles and any extra scope before parsing provider content."""
    try:
        from kagglesdk.security.types.oauth_service import IntrospectTokenRequest
        config = api.config_values
        if (api._authenticated is not True or config.get('auth_method') != 'ACCESS_TOKEN' or
                config.get('username') != owner or not isinstance(config.get('token'), str)):
            return False
        request = IntrospectTokenRequest()
        request.token = config['token']
        with api.build_kaggle_client() as client:
            response = client.security.oauth_client.introspect_token(request)
        if (not active_personal_token(response) or response.username != owner or
                not isinstance(response.scope, str) or len(response.scope) > 1024):
            return False
        scopes = response.scope.split()
        return len(scopes) == 2 and set(scopes) == {'datasets.get:*', 'kernels.get:*'}
    except Exception:
        return False


def validate_readback_args(args):
    if getattr(args, 'evaluation_without_checkpoint', False) and args.operation != 'output':
        raise ValueError('invalid_readback')
    if args.operation in {'quota', 'kernel_token'}:
        if (not isinstance(args.owner, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,49}', args.owner) is None or
                args.run_id is not None or args.version is not None):
            raise ValueError('invalid_readback')
        values = ()
    elif args.operation in {'dataset', 'dataset_discover'}:
        make_owner_dataset_metadata(args.owner, args.run_id)
        values = (args.source_sha256, args.wheelhouse_sha256)
        if ((args.operation == 'dataset' and (type(args.version) is not int or args.version < 1)) or
                (args.operation == 'dataset_discover' and args.version is not None)):
            raise ValueError('invalid_readback')
    elif args.operation in {'kernel', 'status', 'release', 'output', 'chunk', 'page'}:
        make_owner_kaggle_metadata(args.owner, args.run_id, args.accelerator)
        values = (args.runner_sha256,)
        if type(args.version) is not int or args.version != 1:
            raise ValueError('invalid_readback')
        if args.operation in {'output', 'chunk', 'page'}:
            if not isinstance(args.artifact_paths, list) or any(not isinstance(x, str) for x in args.artifact_paths):
                raise ValueError('invalid_readback')
            validate_output_paths(['metrics.json', 'checkpoint/checkpoint.pt', *args.artifact_paths])
        if args.operation in {'chunk', 'page'}:
            validate_chunk_binding(owner=args.owner, run_id=args.run_id, version=args.version,
                artifact_paths=args.artifact_paths, descriptor=args.descriptor, offset=args.offset, max_bytes=args.max_bytes,
                internal_page=args.operation == 'page')
    else:
        raise ValueError('invalid_readback')
    if any(not isinstance(value, str) or re.fullmatch(r'[a-f0-9]{64}', value) is None for value in values):
        raise ValueError('invalid_readback')


def _gpu_reservation(api, owner):
    """A snapshot of time reserved by *currently running* sessions, not usage/allowance."""
    try:
        config = api.config_values
        if (api._authenticated is not True or config.get('auth_method') != 'ACCESS_TOKEN'
                or config.get('username') != owner):
            return 'unknown'
        quota = api.quota_view().gpu_quota
        reserved = quota.time_reserved
        if (type(reserved) is not timedelta or reserved < timedelta(0) or
                type(quota.total_time_allowed) is not timedelta or quota.total_time_allowed <= timedelta(0) or
                type(quota.time_used) is not timedelta or quota.time_used < timedelta(0)):
            return 'unknown'
        return 'none' if reserved == timedelta(0) else 'present'
    except Exception:
        return 'unknown'


def run_readback(api, args):
    validate_readback_args(args)
    if args.operation == 'kernel_token':
        result = {'state': 'ok', 'personal_kernel_scopes_verified':
                  _authorized_personal_scopes(api, args.owner, KERNEL_WRITE_SCOPES)}
        if os.environ.get('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN') == 'true':
            result['trusted_ephemeral_admin_verified'] = _personal_ephemeral_admin(api, args.owner)
        return result
    if args.operation == 'quota':
        # The official SDK reports the authenticated user's GPU allowance,
        # which is not a guarantee of notebook capacity or organization access.
        quota = getattr(api.quota_view(), 'gpu_quota', None)
        total, used = getattr(quota, 'total_time_allowed', None), getattr(quota, 'time_used', None)
        if not isinstance(total, timedelta) or not isinstance(used, timedelta):
            raise ValueError('quota_unavailable')
        total_seconds, used_seconds = total.total_seconds(), used.total_seconds()
        if not 0 <= total_seconds <= 315360000 or not 0 <= used_seconds <= 315360000:
            raise ValueError('quota_unavailable')
        # KaggleApi.authenticate introspects an access token and sets username
        # only when the token is active. This proves a personal username match,
        # not membership or write permission in an organization namespace.
        config = getattr(api, 'config_values', None)
        personal_match = (getattr(api, '_authenticated', False) is True and isinstance(config, dict) and
            config.get('auth_method') == 'ACCESS_TOKEN' and
            isinstance(config.get('username'), str) and config['username'] == args.owner)
        result = {'state': 'ok', 'remaining_seconds': max(0, int(total_seconds - used_seconds)),
                'personal_namespace_verified': personal_match,
                'personal_dataset_scopes_verified': bool(personal_match and _authorized_personal_scopes(api, args.owner))}
        if os.environ.get('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN') == 'true':
            result['trusted_ephemeral_admin_verified'] = bool(personal_match and _personal_ephemeral_admin(api, args.owner))
        return result
    with tempfile.TemporaryDirectory(prefix='gpu-control-kaggle-readback-') as directory:
        if args.operation in {'dataset', 'dataset_discover'}:
            if args.operation == 'dataset_discover':
                discovered = verify_private_dataset(api, args.owner, args.run_id)
                if discovered.get('version') != 1:
                    raise ValueError('dataset_identity_unverified')
                args.version = 1
                return verify_dataset_streamed(api, owner=args.owner, run_id=args.run_id, version=1,
                    source_sha256=args.source_sha256, wheelhouse_sha256=args.wheelhouse_sha256,
                    deadline=time.monotonic() + 10, verify_private=lambda owner, run_id: verify_private_dataset(api, owner, run_id))
            def identity(owner, run_id):
                return verify_private_dataset(api, owner, run_id)
            def download(ref):
                expected = f'{args.owner}/gc-source-{args.run_id}/{args.version}'
                if ref != expected:
                    raise ValueError('readback_identity_mismatch')
                return download_exact_dataset(api, owner=args.owner, run_id=args.run_id,
                    version=args.version, destination=directory)
            return verify_private_dataset_contents(owner=args.owner, run_id=args.run_id, version=args.version,
                source_sha256=args.source_sha256, wheelhouse_sha256=args.wheelhouse_sha256,
                deadline=time.monotonic() + 150, verify_private=identity, download_exact=download)
        kernel_dir = directory
        if args.operation in {'output', 'chunk', 'page'}:
            kernel_dir = str(Path(directory) / 'kernel')
            Path(kernel_dir).mkdir(mode=0o700)
        def observe(ref):
            expected = f'{args.owner}/gc-run-{args.run_id}/{args.version}'
            if ref != expected:
                raise ValueError('readback_identity_mismatch')
            return observe_private_kernel(api, owner=args.owner, run_id=args.run_id, version=args.version)
        def pull(ref):
            expected = f'{args.owner}/gc-run-{args.run_id}/{args.version}'
            if ref != expected:
                raise ValueError('readback_identity_mismatch')
            return pull_exact_kernel(api, owner=args.owner, run_id=args.run_id,
                version=args.version, destination=kernel_dir)
        binding = verify_private_kernel_contents(owner=args.owner, run_id=args.run_id, version=args.version,
            accelerator=args.accelerator, runner_sha256=args.runner_sha256,
            observe_exact=observe, pull_exact=pull)
        if args.operation == 'kernel':
            return binding
        expected_kernel = make_owner_kaggle_metadata(args.owner, args.run_id, args.accelerator)['id']
        if (binding.get('state') != 'submitted' or binding.get('binding_verified') is not True or
                binding.get('private') is not True or type(binding.get('version')) is not int or
                binding['version'] != args.version or
                binding.get('kernel_id') != expected_kernel or binding.get('runner_sha256') != args.runner_sha256 or
                binding.get('dataset_id') != make_owner_dataset_metadata(args.owner, args.run_id)['id']):
            raise ValueError('readback_identity_mismatch')
        if args.operation in {'status', 'release'}:
            observed = observe(f'{expected_kernel}/{args.version}')
            if not isinstance(observed, dict):
                raise ValueError('readback_identity_mismatch')
            status = observed.get('status')
            if (observed.get('kernel_id') != expected_kernel or observed.get('private') is not True or
                    type(observed.get('versionNumber')) is not int or observed['versionNumber'] != args.version or
                    status not in {'queued', 'pending', 'running', 'complete', 'error', 'cancelled'}):
                raise ValueError('readback_identity_mismatch')
            state = ('staging' if status in {'queued', 'pending'} else
                     'running' if status == 'running' else 'cleanup_pending')
            evidence = {}
            if args.operation == 'release':
                evidence['gpu_reservation'] = (_gpu_reservation(api, args.owner)
                    if status == 'complete' else 'unknown')
            return {**evidence, 'state': state, 'provider_state': status, 'kernel_id': expected_kernel,
                    'version': args.version, 'runner_sha256': args.runner_sha256,
                    'binding_verified': True, 'private': True}
        output_dir = Path(directory) / 'output'
        output_dir.mkdir(mode=0o700)
        def observe_identity(owner, run_id, version):
            if (owner, run_id, version) != (args.owner, args.run_id, args.version):
                raise ValueError('readback_identity_mismatch')
            return observe_private_kernel(api, owner=owner, run_id=run_id, version=version)
        if args.operation in {'chunk', 'page'}:
            chunk = read_owner_kaggle_chunk(api, owner=args.owner, run_id=args.run_id, version=args.version,
                artifact_paths=args.artifact_paths, descriptor=args.descriptor, offset=args.offset,
                max_bytes=args.max_bytes, observe_exact=observe_identity, internal_page=args.operation == 'page')
            return {'state': 'succeeded', 'chunk': chunk, 'kernel_id': expected_kernel,
                    'version': args.version, 'runner_sha256': args.runner_sha256,
                    'binding_verified': True, 'private': True}
        result = read_owner_kaggle_output_streamed(api, owner=args.owner, run_id=args.run_id, version=args.version,
            artifact_paths=args.artifact_paths, destination=output_dir, observe_exact=observe_identity,
            max_total_bytes=64 * 1024**2,
            require_checkpoint=not getattr(args, 'evaluation_without_checkpoint', False))
        return {**result, 'kernel_id': expected_kernel, 'version': args.version,
                'runner_sha256': args.runner_sha256, 'binding_verified': True, 'private': True}


def _apply_limits(operation):
    # A parent watchdog is still required: cooperative deadlines and signal
    # handling cannot guarantee interruption of every native I/O operation.
    small = operation in {'chunk', 'page', 'status', 'release', 'quota', 'kernel_token', 'dataset_discover'}
    timeout = 15 if small else 180
    file_limit = 3 * 1024**2 if small else MAX_DATASET_ZIP_BYTES
    memory_limit = 512 * 1024**2 if small else 2 * 1024**3
    signal.alarm(timeout)
    resource.setrlimit(resource.RLIMIT_CPU, (timeout, timeout))
    resource.setrlimit(resource.RLIMIT_FSIZE, (file_limit, file_limit))
    resource.setrlimit(resource.RLIMIT_AS, (memory_limit, memory_limit))


def main(argv=None, *, api_factory=None, apply_limits=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('operation', choices=('dataset', 'dataset_discover', 'kernel', 'status', 'release', 'output', 'chunk', 'page', 'quota', 'kernel_token'))
    parser.add_argument('--owner')
    parser.add_argument('--run-id')
    parser.add_argument('--version', type=int)
    parser.add_argument('--source-sha256')
    parser.add_argument('--wheelhouse-sha256')
    parser.add_argument('--runner-sha256')
    parser.add_argument('--accelerator')
    parser.add_argument('--artifact-path', action='append', default=[], dest='artifact_paths')
    parser.add_argument('--descriptor')
    parser.add_argument('--offset', type=int)
    parser.add_argument('--max-bytes', type=int)
    parser.add_argument('--evaluation-without-checkpoint', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.operation in {'chunk', 'page'}:
            if not isinstance(args.descriptor, str) or len(args.descriptor) > 2048:
                raise ValueError('invalid_readback')
            args.descriptor = json.loads(args.descriptor)
        validate_readback_args(args)
        if apply_limits is None:
            _apply_limits(args.operation)
        else:
            apply_limits()
        if api_factory is None:
            with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
                from kaggle.api.kaggle_api_extended import KaggleApi
                api = KaggleApi()
                api.authenticate()
        else:
            api = api_factory()
        with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
            if args.operation not in {'quota', 'kernel_token'} and not _authorized_readback_token(api, args.owner):
                raise ValueError('read_only_scope_unverified')
            try:
                result = run_readback(api, args)
            except KernelReadForbidden:
                if args.operation not in {'status', 'release'}:
                    raise
                result = {'state':'error', 'reason':'KAGGLE_KERNEL_READ_FORBIDDEN'}
        output = json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False)
        output_limit = (4 * ((PAGE_BYTES + 2) // 3) + 8192 if args.operation == 'page'
                        else 65536 if args.operation in {'output', 'chunk'} else 8192)
        if len(output.encode('utf-8')) > output_limit:
            raise ValueError('readback_output_too_large')
        print(output, flush=True)
        return 0
    except Exception:
        print('{"state":"error","reason":"PROVIDER_READBACK_FAILED"}', flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
