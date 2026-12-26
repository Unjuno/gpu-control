"""Prepare one authenticated source for Kaggle in the trusted CPU stage.

The caller owns authorization, budget reservation, the one-shot stage claim,
and later provider submission. This module never calls Kaggle or starts a GPU.
"""
import json
import os
from pathlib import Path

from custom_training_dependencies import standalone_plan, stage_without_wheels
from custom_training_stage import remove_created_stage_tree, stage_to_mounts
from owner_kaggle_assembly import assemble_owner_kaggle_inputs
from owner_kaggle_stage_contract import validate_stage_inputs
from owner_kaggle_metadata import OWNER_KAGGLE_RECOVERY_MAX_BYTES


def stage_owner_kaggle_to_mounts(plan, *, account, accelerator, source_token=None,
                                  source_root='/source-store', checkpoint_root='/checkpoint-store',
                                  stage=stage_to_mounts, assemble=assemble_owner_kaggle_inputs):
    validate_stage_inputs(plan, account, accelerator, source_token)
    source_root, checkpoint_root = Path(source_root), Path(checkpoint_root)
    run_id = plan['run_id']
    source, checkpoint, target = source_root / run_id, checkpoint_root / run_id, source_root / (run_id + '-kaggle')
    if target.exists() or target.is_symlink():
        raise ValueError('training_stage_already_exists')
    staged = assembled = False
    source_identity = checkpoint_identity = target_identity = None
    try:
        binding = stage(plan['repository'], plan['commit'], run_id, source_root=str(source_root),
                        checkpoint_root=str(checkpoint_root), source_token=source_token,
                        max_dataset_bytes=plan.get('dataset_source_wheel_bytes_limit', OWNER_KAGGLE_RECOVERY_MAX_BYTES),
                        allow_kaggle_runtime_packages=True,
                        **({'download': stage_without_wheels} if standalone_plan(plan, 'kaggle') else {}),
                        **({'experiment_overlay':plan['experiment_overlay']} if 'experiment_overlay' in plan else {}),
                        **({'kaggle_runtime_selection': {'names':plan['kaggle_runtime_package_names'],
                            'packages':plan['kaggle_runtime_packages']}}
                           if 'kaggle_runtime_package_names' in plan else {}))
        staged = True
        info = source.lstat()
        source_identity = (info.st_dev, info.st_ino)
        info = checkpoint.lstat()
        checkpoint_identity = (info.st_dev, info.st_ino)
        result = assemble(target, objects=source, wheelhouse=source / 'wheelhouse', plan=plan,
                          stage_binding=binding, kaggle_owner=account, accelerator=accelerator)
        assembled = True
        info = target.lstat()
        target_identity = (info.st_dev, info.st_ino)
        result = {**result, 'repository': plan['repository'], 'manifest_sha256': plan['manifest_sha256'],
                  'lock_sha256': plan['lock_sha256'], 'dependencies_lock': plan['dependencies_lock'],
                  'entrypoint': plan['command'][1], 'runtime_seconds': plan['runtime_seconds']}
        marker = target / '.gpu-control-kaggle-stage.json'
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump({**result, 'wheelhouse_sha256': binding['wheelhouse_sha256']}, stream,
                      sort_keys=True, separators=(',', ':'))
        return {**result, 'wheelhouse_sha256': binding['wheelhouse_sha256']}
    except Exception:
        if staged:
            cleanup_failed = (source_identity is None or checkpoint_identity is None or
                              assembled and target_identity is None)
            for path, identity in ((source, source_identity), (checkpoint, checkpoint_identity),
                                   (target, target_identity if assembled else None)):
                if identity is not None:
                    try:
                        remove_created_stage_tree(path, identity)
                    except (OSError, ValueError):
                        cleanup_failed = True
            if cleanup_failed:
                raise ValueError('stage_cleanup_unconfirmed') from None
        raise
