"""Fixed checkpoint export worker; never execute repository code.

The parent must supply an authenticated, one-shot run-bound claim, enforce a
hard process deadline and a private quota-limited scratch filesystem, and
reconcile any ambiguous result without starting a second worker. This module
does not authenticate the parent or reserve compute by itself.
"""
import contextlib
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from owner_kaggle_adapter_readback import validate_kaggle_checkpoint_export_request
from owner_kaggle_checkpoint_export import export_verified_owner_kaggle_checkpoint
from owner_kaggle_live_readback import _DiscardOutput, observe_private_kernel, pull_exact_kernel
from owner_kaggle_readback_entrypoint import _read_only_personal_scopes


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
        if not _read_only_personal_scopes(api, account):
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
