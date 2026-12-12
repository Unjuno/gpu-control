"""Fixed, trusted Kaggle source staging process; never runs repository code."""
import json
import os

from owner_kaggle_stage import stage_owner_kaggle_to_mounts


def main():
    plan = {'repository': os.environ['GPU_CONTROL_REPOSITORY'], 'commit': os.environ['GPU_CONTROL_COMMIT'],
        'run_id': os.environ['GPU_CONTROL_RUN_ID'], 'manifest_sha256': os.environ['GPU_CONTROL_MANIFEST_SHA256'],
        'lock_sha256': os.environ['GPU_CONTROL_LOCK_SHA256'], 'dependencies_lock': os.environ['GPU_CONTROL_DEPENDENCIES_LOCK'],
        'command': ['python', os.environ['GPU_CONTROL_ENTRYPOINT']],
        'runtime_seconds': int(os.environ['GPU_CONTROL_RUNTIME_SECONDS']),
        'manifest': {'task': os.environ.get('GPU_CONTROL_TASK', 'train')}}
    dataset_limit = os.environ.get('GPU_CONTROL_DATASET_MAX_BYTES')
    if dataset_limit is not None:
        plan['dataset_source_wheel_bytes_limit'] = int(dataset_limit)
    arguments = os.environ.get('GPU_CONTROL_ARGUMENTS')
    if arguments is not None:
        if len(arguments.encode('utf-8')) > 8192:
            raise ValueError('invalid_kaggle_stage')
        value=json.loads(arguments)
        if not isinstance(value,list):
            raise ValueError('invalid_kaggle_stage')
        plan['command'].extend(value)
        plan['manifest']['arguments']=value
    selection = os.environ.get('GPU_CONTROL_KAGGLE_RUNTIME_SELECTION')
    if selection is not None:
        if len(selection.encode('utf-8')) > 16384:
            raise ValueError('invalid_kaggle_stage')
        value = json.loads(selection)
        if not isinstance(value, dict) or set(value) != {'names','packages'}:
            raise ValueError('invalid_kaggle_stage')
        plan['kaggle_runtime_package_names'], plan['kaggle_runtime_packages'] = value['names'], value['packages']
    overlay = os.environ.get('GPU_CONTROL_EXPERIMENT_OVERLAY')
    if overlay is not None:
        if len(overlay.encode('utf-8')) > 49152:
            raise ValueError('invalid_kaggle_stage')
        plan['experiment_overlay'] = json.loads(overlay)
        plan['manifest'] = json.loads(plan['experiment_overlay']['manifest_json'])
    result = stage_owner_kaggle_to_mounts(plan, account=os.environ['GPU_CONTROL_KAGGLE_ACCOUNT'],
        accelerator=os.environ['GPU_CONTROL_KAGGLE_ACCELERATOR'],
        source_token=os.environ.get('GPU_CONTROL_SOURCE_TOKEN') or None)
    print(json.dumps(result, sort_keys=True, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        # Provider and Git exceptions can contain private source details.
        print('{"state":"error","reason":"TRAINING_STAGE_FAILED"}', flush=True)
        raise SystemExit(1) from None
