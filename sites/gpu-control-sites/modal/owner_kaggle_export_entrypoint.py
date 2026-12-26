"""Fixed checkpoint export worker; never execute repository code.

The parent must supply an authenticated, one-shot run-bound claim, enforce a
hard process deadline and a private quota-limited scratch filesystem, and
reconcile any ambiguous result without starting a second worker. This module
does not authenticate the parent or reserve compute by itself.
"""
import contextlib
import json
import os
from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
import time

from owner_kaggle_adapter_readback import validate_kaggle_checkpoint_export_request
from owner_kaggle_checkpoint_export import export_verified_owner_kaggle_checkpoint
from owner_kaggle_live_readback import _DiscardOutput, observe_private_kernel, pull_exact_kernel
from owner_kaggle_readback_entrypoint import _authorized_readback_token


def export_once(api, *, sites_owner, signed_args, account, artifact_repo, artifact_store,
                scratch_root, runtime_seconds, clock=time.monotonic):
    """Export one authenticated owner's exact checkpoint using read-only Kaggle access."""
    if type(runtime_seconds) is not int or not 30 <= runtime_seconds <= 600:
        raise ValueError('invalid_export_runtime')
    options = validate_kaggle_checkpoint_export_request(
        sites_owner, signed_args, account=account, artifact_repo=artifact_repo)
    root = Path(scratch_root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('export_worker_not_ready')
    with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
        # Accept either the restricted read-only token or the explicitly
        # enabled, identity-verified temporary control token used by the
        # existing isolated readback path. The parent must mint and pass the
        # child credential; introspection cannot prove token ancestry.
        if not _authorized_readback_token(api, account):
            raise ValueError('export_worker_not_ready')
    deadline = clock() + runtime_seconds - 10
    with TemporaryDirectory(prefix='gpu-control-export-worker-', dir=root) as temp:
        kernel_root = Path(temp) / 'kernel'
        kernel_root.mkdir(mode=0o700)
        expected = f"{account}/gc-run-{options['run_id']}/{options['version']}"

        def observe(ref):
            if ref != expected:
                raise ValueError('export_identity_mismatch')
            return observe_private_kernel(api, owner=account, run_id=options['run_id'], version=options['version'])

        def pull(ref):
            if ref != expected:
                raise ValueError('export_identity_mismatch')
            return pull_exact_kernel(api, owner=account, run_id=options['run_id'],
                                     version=options['version'], destination=kernel_root)

        # SDK output can contain provider credentials and signed URLs. The
        # worker is a dedicated process; no untrusted source is run here.
        with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
            return export_verified_owner_kaggle_checkpoint(api, sites_owner=sites_owner,
                signed_args=signed_args, account=account, artifact_repo=artifact_repo,
                artifact_store=artifact_store, scratch_root=temp, observe_exact=observe,
                pull_exact=pull, deadline=deadline)


def main():
    """Consume a bounded request from the already authenticated parent."""
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError('invalid_export_request')
        request = json.loads(raw)
        if not isinstance(request, dict) or set(request) != {'owner', 'arguments'}:
            raise ValueError('invalid_export_request')
        account = os.environ.get('GPU_CONTROL_KAGGLE_ACCOUNT', '')
        repo = os.environ.get('GPU_CONTROL_ARTIFACT_REPO', '')
        token = os.environ.get('HF_ARTIFACT_WRITE_TOKEN', '')
        root = os.environ.get('GPU_CONTROL_EXPORT_SCRATCH', '')
        runtime = int(os.environ.get('GPU_CONTROL_EXPORT_RUNTIME_SECONDS', '0'))
        if (not token or not root or not Path(root).is_absolute() or
                Path(root).is_symlink() or not Path(root).is_dir()):
            raise ValueError('export_worker_not_ready')
        if not 30 <= runtime <= 600:
            raise ValueError('invalid_export_runtime')
        options = validate_kaggle_checkpoint_export_request(request['owner'], request['arguments'],
                                                            account=account, artifact_repo=repo)
        # This per-file ceiling complements, but cannot replace, the private
        # filesystem's aggregate quota required from the sandbox caller.
        file_limit = max(options['descriptor']['size_bytes'], 16 * 1024**2)
        resource.setrlimit(resource.RLIMIT_FSIZE, (file_limit, file_limit))
        # All SDK cache/download files stay under the caller's private quota.
        with TemporaryDirectory(prefix='gpu-control-hf-cache-', dir=root) as cache:
            os.environ['HF_HOME'] = cache
            with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
                from kaggle.api.kaggle_api_extended import KaggleApi
                from provider_runtime.huggingface_artifacts import HuggingFaceArtifactStore
                from provider_runtime.settings import ProviderSettings
                settings = ProviderSettings(hf_artifact_write_token=token, hf_artifact_repositories=(repo,))
                settings.validate()
                api = KaggleApi()
                api.authenticate()
                store = HuggingFaceArtifactStore(settings, max_bytes=1024**3)
                receipt = export_once(api, sites_owner=request['owner'], signed_args=request['arguments'],
                    account=account, artifact_repo=repo, artifact_store=store,
                    scratch_root=root, runtime_seconds=runtime)
        output = json.dumps({'state':'exported', 'receipt':receipt}, sort_keys=True, separators=(',', ':'))
        if len(output.encode('utf-8')) > 4096:
            raise ValueError('invalid_export_receipt')
        print(output, flush=True)
        return 0
    except BaseException:
        # Never disclose SDK errors, private URLs, tokens or partial results.
        print('{"state":"uncertain"}', flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
