"""Validate only the inputs to the fixed Kaggle source stage."""
import hashlib
import json
import re
from custom_training_fetch import valid_source_token
from custom_training_plan import validate_custom_command
from owner_kaggle_metadata import make_owner_kaggle_metadata
from custom_training_dependencies import validate_kaggle_runtime_packages


def validate_stage_inputs(plan, account, accelerator, source_token):
    if not isinstance(plan, dict):
        raise ValueError('invalid_kaggle_stage')
    if 'dataset_source_wheel_bytes_limit' in plan and (
            type(plan['dataset_source_wheel_bytes_limit']) is not int or
            not 1 <= plan['dataset_source_wheel_bytes_limit'] <= 4 * 1024**3 + 64 * 1024**2):
        raise ValueError('invalid_kaggle_stage')
    run_id, commit, repository = plan.get('run_id'), plan.get('commit'), plan.get('repository')
    if (not isinstance(run_id, str) or re.fullmatch(r'[a-f0-9]{32}', run_id) is None or
            not isinstance(commit, str) or re.fullmatch(r'[a-f0-9]{40}', commit) is None or
            not isinstance(repository, str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}', repository) is None or
            repository.split('/')[1] in {'.', '..'} or
            type(plan.get('runtime_seconds')) is not int or not 1 <= plan['runtime_seconds'] <= 3000 or
            any(not isinstance(plan.get(key), str) or re.fullmatch(r'[a-f0-9]{64}', plan[key]) is None
                for key in ('manifest_sha256', 'lock_sha256')) or
            not isinstance(plan.get('dependencies_lock'), str) or len(plan['dependencies_lock']) > 240 or
            not plan['dependencies_lock'].endswith('.lock') or
            any(part in {'', '.', '..'} or re.fullmatch(r'[A-Za-z0-9_.-]+', part) is None
                for part in plan['dependencies_lock'].split('/')) or
            source_token is not None and not valid_source_token(source_token)):
        raise ValueError('invalid_kaggle_stage')
    validate_custom_command(plan.get('command'), allow_arguments=True)
    manifest = plan.get('manifest', {})
    if not isinstance(manifest, dict) or manifest.get('task', 'train') not in ('train', 'evaluate'):
        raise ValueError('invalid_kaggle_stage')
    if plan['command'][2:] != manifest.get('arguments', []):
        raise ValueError('invalid_kaggle_stage')
    overlay = plan.get('experiment_overlay')
    if overlay is not None:
        if (not isinstance(overlay, dict) or set(overlay) != {'manifest_json','lock_text'} or
                not isinstance(overlay['manifest_json'], str) or not isinstance(overlay['lock_text'], str) or
                not 1 <= len(overlay['manifest_json'].encode('utf-8')) <= 8192 or
                not 1 <= len(overlay['lock_text'].encode('utf-8')) <= 32768 or
                len(json.dumps(overlay,ensure_ascii=False,sort_keys=True,separators=(',', ':')).encode('utf-8')) > 49152 or
                hashlib.sha256(overlay['manifest_json'].encode('utf-8')).hexdigest() != plan['manifest_sha256'] or
                hashlib.sha256(overlay['lock_text'].encode('utf-8')).hexdigest() != plan['lock_sha256'] or
                plan['dependencies_lock'] != '.gpu-control/generated-requirements.lock'):
            raise ValueError('invalid_kaggle_stage')
        try:
            if json.loads(overlay['manifest_json']) != manifest:
                raise ValueError('invalid_kaggle_stage')
        except (ValueError, TypeError):
            raise ValueError('invalid_kaggle_stage') from None
    names, packages = plan.get('kaggle_runtime_package_names'), plan.get('kaggle_runtime_packages')
    if names is not None or packages is not None:
        if (not isinstance(names, list) or not 1 <= len(names) <= 32 or
                any(not isinstance(name, str) for name in names) or names != sorted(set(names))):
            raise ValueError('invalid_kaggle_stage')
        packages = validate_kaggle_runtime_packages(packages)
        if any(name not in packages for name in names):
            raise ValueError('invalid_kaggle_stage')
    make_owner_kaggle_metadata(account, run_id, accelerator)
