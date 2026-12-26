"""Independently verify a bounded owner-Kaggle output snapshot.

The caller must authenticate and bind the exact owner, plan and provider
version, verify terminal state, and download into an isolated, quota-limited
directory with no concurrent writer. This function does not prove any of
those conditions, GPU usage, provider cleanup, or external billing.
"""
import json
import re
import stat
from pathlib import Path

from custom_training_job import artifacts_manifest, checkpoint_manifest, metrics_manifest
from custom_training_plan import validate_output_paths
from owner_kaggle_submit import _read_regular


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_result_key')
        result[key] = value
    return result


def parse_owner_kaggle_report(raw):
    try:
        value = json.loads(raw, object_pairs_hook=_unique_object,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid_result_number')))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError('invalid_output_snapshot') from exc
    required = {'state', 'exit_code', 'output', 'output_truncated', 'gpu_activity_seen',
                'checkpoint', 'metrics', 'artifacts', 'gpu_usage_evidence'}
    if not isinstance(value, dict) or set(value) not in (required, required | {'failure_code'}):
        raise ValueError('invalid_output_snapshot')
    try:
        output_bytes = len(value['output'].encode('utf-8')) if isinstance(value['output'], str) else None
    except UnicodeError as exc:
        raise ValueError('invalid_output_snapshot') from exc
    if (not isinstance(value['state'], str) or value['state'] not in {'succeeded', 'failed'} or
            not (value['exit_code'] is None or type(value['exit_code']) is int and 0 <= value['exit_code'] <= 255) or
            output_bytes is None or output_bytes > 8192 or
            type(value['output_truncated']) is not bool or type(value['gpu_activity_seen']) is not bool or
            value['gpu_usage_evidence'] != ('process_sm_observed' if value['gpu_activity_seen'] else 'unverified') or
            ('failure_code' in value and (not isinstance(value['failure_code'], str) or
             re.fullmatch(r'[A-Z][A-Z0-9_]{0,127}', value['failure_code']) is None))):
        raise ValueError('invalid_output_snapshot')
    return value


def verify_owner_kaggle_report(value, *, artifact_paths, checkpoint, metrics, artifacts, require_checkpoint=True):
    if not isinstance(artifact_paths, list) or any(not isinstance(path, str) for path in artifact_paths):
        raise ValueError('invalid_output_snapshot')
    validate_output_paths(['metrics.json', 'checkpoint/checkpoint.pt', *artifact_paths])
    if (checkpoint != value['checkpoint'] or metrics != value['metrics'] or artifacts != value['artifacts']):
        raise ValueError('output_digest_mismatch')
    if type(require_checkpoint) is not bool:
        raise ValueError('invalid_output_snapshot')
    if value['state'] == 'succeeded':
        if (value['exit_code'] != 0 or require_checkpoint and checkpoint is None or metrics is None or
                len(artifacts) != len(artifact_paths) or 'failure_code' in value):
            raise ValueError('invalid_output_snapshot')
        state = 'completed_gpu_unverified'
    else:
        if value['exit_code'] == 0 and 'failure_code' not in value:
            raise ValueError('invalid_output_snapshot')
        state = 'failed'
    return {'state': state, 'gpu_used': None, **({'kaggle_process_sm_observed': True} if value['gpu_activity_seen'] else {}), 'exit_code': value['exit_code'],
            'checkpoint': checkpoint, 'metrics': metrics, 'artifacts': artifacts,
            'output': value['output'], 'output_truncated': value['output_truncated'],
            **({'failure_code': value['failure_code']} if 'failure_code' in value else {})}


def verify_owner_kaggle_output(root, *, artifact_paths, require_checkpoint=True):
    root = Path(root)
    try:
        if not stat.S_ISDIR(root.lstat().st_mode):
            raise ValueError('invalid_output_snapshot')
        output = root / 'checkpoint'
        if not stat.S_ISDIR(output.lstat().st_mode):
            raise ValueError('invalid_output_snapshot')
        raw = _read_regular(root / 'gpu-control-result.json', 65536)
        value = parse_owner_kaggle_report(raw)
    except OSError as exc:
        raise ValueError('invalid_output_snapshot') from exc
    checkpoint = checkpoint_manifest(output) if value['checkpoint'] is not None else None
    metrics = metrics_manifest(output) if value['metrics'] is not None else None
    artifacts = artifacts_manifest(output, artifact_paths) if value['artifacts'] else []
    return verify_owner_kaggle_report(value, artifact_paths=artifact_paths,
                                      checkpoint=checkpoint, metrics=metrics, artifacts=artifacts,
                                      require_checkpoint=require_checkpoint)
