"""Compose one-shot Kaggle operations with independent provider readback.

These helpers are not exposed routes. Callers must authenticate the owner and
plan, enforce quota/cost and provider admission, supply persistent atomic
claims, isolate the worker, and bound every external callback with hard limits.
"""
from owner_kaggle_archive_verify import verify_private_dataset_contents
from owner_kaggle_kernel_verify import verify_private_kernel_contents
from owner_kaggle_submit import submit_owner_kernel
from owner_kaggle_upload import upload_owner_dataset


def upload_and_verify_owner_dataset(*, owner, run_id, fingerprint, source_sha256, wheelhouse_sha256,
                                    stage, store, runner=None, verify_private, download_exact, deadline):
    result = upload_owner_dataset(owner=owner, run_id=run_id, fingerprint=fingerprint,
        source_sha256=source_sha256, wheelhouse_sha256=wheelhouse_sha256, stage=stage,
        store=store, runner=runner, verify=verify_private)
    if result.get('state') != 'verified':
        return result
    try:
        return verify_private_dataset_contents(owner=owner, run_id=run_id, version=result['version'],
            source_sha256=source_sha256, wheelhouse_sha256=wheelhouse_sha256,
            verify_private=verify_private, download_exact=download_exact, deadline=deadline)
    except Exception:
        return {'state': 'uncertain'}


def submit_and_verify_owner_kernel(*, owner, run_id, fingerprint, accelerator, runtime_seconds,
                                   runner_sha256, dataset_version, stage, store, runner,
                                   verify_dataset, verify_absent, observe_exact, pull_exact):
    result = submit_owner_kernel(owner=owner, run_id=run_id, fingerprint=fingerprint,
        accelerator=accelerator, runtime_seconds=runtime_seconds, runner_sha256=runner_sha256,
        dataset_version=dataset_version, stage=stage, store=store, runner=runner,
        verify_dataset=verify_dataset, verify_absent=verify_absent)
    if result.get('state') != 'submitted':
        return result
    try:
        return verify_private_kernel_contents(owner=owner, run_id=run_id, version=result['version'],
            accelerator=accelerator, runner_sha256=runner_sha256,
            observe_exact=observe_exact, pull_exact=pull_exact)
    except Exception:
        return {'state': 'uncertain'}
