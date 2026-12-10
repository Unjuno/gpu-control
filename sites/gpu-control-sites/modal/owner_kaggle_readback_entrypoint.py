"""Dedicated bounded process for read-only Kaggle owner-run verification.

The parent must authenticate the owner, bind the Kaggle account to the plan,
provide only the Kaggle credential, enforce a hard wall timeout, and discard
stderr. This process never submits, modifies or executes provider resources.
"""
import argparse
import contextlib
import json
import re
import resource
import signal
import tempfile
import time

from owner_kaggle_archive_verify import MAX_DATASET_ZIP_BYTES, verify_private_dataset_contents
from owner_kaggle_kernel_verify import verify_private_kernel_contents
from owner_kaggle_live_readback import _DiscardOutput, download_exact_dataset, observe_private_kernel, pull_exact_kernel
from owner_kaggle_metadata import make_owner_dataset_metadata, make_owner_kaggle_metadata
from owner_kaggle_provider import verify_private_dataset


def validate_readback_args(args):
    if args.operation == 'dataset':
        make_owner_dataset_metadata(args.owner, args.run_id)
        values = (args.source_sha256, args.wheelhouse_sha256)
        if type(args.version) is not int or args.version < 1:
            raise ValueError('invalid_readback')
    elif args.operation == 'kernel':
        make_owner_kaggle_metadata(args.owner, args.run_id, args.accelerator)
        values = (args.runner_sha256,)
        if type(args.version) is not int or args.version != 1:
            raise ValueError('invalid_readback')
    else:
        raise ValueError('invalid_readback')
    if any(not isinstance(value, str) or re.fullmatch(r'[a-f0-9]{64}', value) is None for value in values):
        raise ValueError('invalid_readback')


def run_readback(api, args):
    validate_readback_args(args)
    with tempfile.TemporaryDirectory(prefix='gpu-control-kaggle-readback-') as directory:
        if args.operation == 'dataset':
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
                version=args.version, destination=directory)
        return verify_private_kernel_contents(owner=args.owner, run_id=args.run_id, version=args.version,
            accelerator=args.accelerator, runner_sha256=args.runner_sha256,
            observe_exact=observe, pull_exact=pull)


def _apply_limits():
    # A parent watchdog is still required: cooperative deadlines and signal
    # handling cannot guarantee interruption of every native I/O operation.
    signal.alarm(180)
    resource.setrlimit(resource.RLIMIT_CPU, (180, 180))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_DATASET_ZIP_BYTES, MAX_DATASET_ZIP_BYTES))
    resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))


def main(argv=None, *, api_factory=None, apply_limits=_apply_limits):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('operation', choices=('dataset', 'kernel'))
    parser.add_argument('--owner', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--version', type=int, required=True)
    parser.add_argument('--source-sha256')
    parser.add_argument('--wheelhouse-sha256')
    parser.add_argument('--runner-sha256')
    parser.add_argument('--accelerator')
    args = parser.parse_args(argv)
    try:
        validate_readback_args(args)
        apply_limits()
        if api_factory is None:
            with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
                from kaggle.api.kaggle_api_extended import KaggleApi
                api = KaggleApi()
                api.authenticate()
        else:
            api = api_factory()
        with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
            result = run_readback(api, args)
        output = json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False)
        if len(output.encode('utf-8')) > 8192:
            raise ValueError('readback_output_too_large')
        print(output, flush=True)
        return 0
    except Exception:
        print('{"state":"error","reason":"PROVIDER_READBACK_FAILED"}', flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
