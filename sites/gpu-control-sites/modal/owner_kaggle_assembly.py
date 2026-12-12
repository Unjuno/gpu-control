"""Assemble owner Kaggle inputs from an existing verified training stage.

This does not upload, submit, alter admission, or prove provider isolation. The
caller must pass an authenticated, immutable plan and trusted stage binding.
"""
import shutil
from pathlib import Path

from custom_training_backend import CustomTrainingBackend
from owner_kaggle_dataset_stage import stage_owner_dataset
from owner_kaggle_kernel_stage import stage_owner_kernel
from owner_kaggle_metadata import OWNER_KAGGLE_RECOVERY_MAX_BYTES
from owner_source_bundle import build_owner_source_bundle


def assemble_owner_kaggle_inputs(destination, *, objects, wheelhouse, plan, stage_binding,
                                 kaggle_owner, accelerator):
    if not CustomTrainingBackend._valid_stage_binding(stage_binding, plan, allow_empty=True):
        raise ValueError('training_source_binding_mismatch')
    bundle = build_owner_source_bundle(objects, plan['commit'],
        **({'overlay':plan['experiment_overlay']} if 'experiment_overlay' in plan else {}))
    if bundle['commit'] != plan['commit']:
        raise ValueError('training_source_binding_mismatch')
    target = Path(destination)
    created = completed = False
    try:
        target.mkdir(mode=0o700, parents=False, exist_ok=False)
        created = True
        dataset = stage_owner_dataset(target / 'dataset', kaggle_owner, plan['run_id'],
            bundle['archive'], bundle['sha256'], wheelhouse, stage_binding['wheelhouse_sha256'],
            max_dataset_bytes=plan.get('dataset_source_wheel_bytes_limit', OWNER_KAGGLE_RECOVERY_MAX_BYTES))
        if (dataset['wheelhouse_bytes'] != stage_binding['wheelhouse_bytes'] or
                dataset['wheelhouse_packages'] != stage_binding['wheelhouse_packages']):
            raise ValueError('training_source_binding_mismatch')
        kernel = stage_owner_kernel(target / 'kernel', owner=kaggle_owner, run_id=plan['run_id'],
            accelerator=accelerator, source_sha256=bundle['sha256'],
            manifest_sha256=plan['manifest_sha256'], lock_sha256=plan['lock_sha256'],
            wheelhouse_sha256=stage_binding['wheelhouse_sha256'], entrypoint=plan['command'][1],
            runtime_seconds=plan['runtime_seconds'], task=plan.get('manifest', {}).get('task', 'train'),
            **({'kaggle_runtime_selection':{'names':plan['kaggle_runtime_package_names'],
                'packages':plan['kaggle_runtime_packages']}} if 'kaggle_runtime_package_names' in plan else {}))
        completed = True
        return {'commit': bundle['commit'], 'source_sha256': bundle['sha256'],
                'dataset_id': dataset['dataset_id'], 'kernel_id': kernel['kernel_id'],
                'runner_sha256': kernel['runner_sha256']}
    finally:
        if created and not completed:
            shutil.rmtree(target)
