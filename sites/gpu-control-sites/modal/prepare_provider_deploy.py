"""Prepare an exact-commit provider adapter deployment without local extra files."""
import argparse
import asyncio
import hashlib
import inspect
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

from provider_image_manifest import PROVIDER_IMAGE_FILES

ROOT = Path(__file__).resolve().parent
RELATIVE_ROOT = PurePosixPath('sites/gpu-control-sites/modal')


def prepare_provider_snapshot(commit, destination):
    if not re.fullmatch(r'[0-9a-f]{40}', commit or ''):
        raise ValueError('full_source_commit_required')
    root = Path(subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', '--show-toplevel'], text=True).strip())
    head = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    if head != commit:
        raise ValueError('source_commit_does_not_match_head')
    # The helper and manifest executing locally must be the reviewed versions.
    for name in (Path(__file__).name, 'provider_image_manifest.py'):
        committed = subprocess.check_output(['git', '-C', str(root), 'show', f'{commit}:{RELATIVE_ROOT / name}'])
        if (ROOT / name).read_bytes() != committed:
            raise ValueError('deploy_preflight_has_uncommitted_changes')
    dest = Path(destination) / RELATIVE_ROOT
    digests = {}
    for name in sorted(PROVIDER_IMAGE_FILES):
        part = PurePosixPath(name)
        if part.is_absolute() or not part.parts or any(p in ('', '.', '..') for p in part.parts):
            raise ValueError('invalid_provider_image_path')
        path = RELATIVE_ROOT / part
        info = subprocess.check_output(['git', '-C', str(root), 'ls-tree', commit, '--', str(path)], text=True).strip()
        if not (info.startswith('100644 blob ') or info.startswith('100755 blob ')):
            raise ValueError('provider_image_source_not_regular')
        data = subprocess.check_output(['git', '-C', str(root), 'show', f'{commit}:{path}'])
        if not data or len(data) > 1024 * 1024:
            raise ValueError('provider_image_source_invalid')
        target = dest / part
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        digests[name] = hashlib.sha256(data).hexdigest()
    return dest, digests


# Only reuse the known unjuno/main topology. Never read environment values or
# transfer the API's provider credentials to the training worker.
TRAINING_KEYS = frozenset("""
OWNER_KAGGLE_OUTPUT_READ_ENABLED OWNER_KAGGLE_DATASET_SENDER_ENABLED
OWNER_KAGGLE_ISOLATED_READBACK_ENABLED OWNER_KAGGLE_PAGE_READ_ENABLED
OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED OWNER_TRAINING_MONTHLY_MICROUSD
OWNER_HF_SEPARATE_SECRET_ENABLED OWNER_TRAINING_HOURLY_MICROUSD
OWNER_TRAINING_MAX_COST_MICROUSD OWNER_TRAINING_RUNTIME_PYTHON_VERSION
OWNER_TRAINING_MAX_RUNTIME_SECONDS OWNER_TRAINING_RUNTIME_IMAGE_ID
OWNER_KAGGLE_KERNEL_SENDER_ENABLED OWNER_KAGGLE_SENDER_RELEASE_ENABLED
OWNER_TRAINING_QUOTE_EXPIRES_AT OWNER_KAGGLE_VERIFY_SENDER_ENABLED
OWNER_HF_EXPECTED_ACCOUNT OWNER_HF_QUOTA_READ_ENABLED OWNER_TRAINING_ADMISSION_ENABLED
OWNER_KAGGLE_ADMISSION_ENABLED MAP_TRAINING_CONTROL_PLANE_SHA OWNER_TRAINING_STAGING_HOURLY_MICROUSD
""".split())
PRICE_KEYS = {'OWNER_TRAINING_HOURLY_MICROUSD','OWNER_TRAINING_STAGING_HOURLY_MICROUSD',
              'OWNER_TRAINING_QUOTE_EXPIRES_AT'}
RUNPOD_FLAG = 'OWNER_RUNPOD_SOURCE_STAGE_ENABLED'
SANDBOX_FLAG = 'OWNER_KAGGLE_SANDBOX_READBACK_ENABLED'


def preserved_environment(bindings):
    expected = {
        'provider_adapter_api': ['gpu-control-worker', 'gpu-control-provider-adapter-auth', 'gpu-control-hf-owner-eval'],
        'custom_training_worker': ['gpu-control-provider-adapter-auth'],
    }
    result = {}
    for tag, names in expected.items():
        rows = bindings[tag]
        if ([name for _, name, _ in rows if name] != names or
                any(binding for binding in rows[:len(names)] if not binding[1])):
            raise ValueError('unexpected_provider_credentials')
        anonymous = rows[len(names):]
        keys = [frozenset(row[2]) for row in anonymous]
        if tag == 'custom_training_worker' and len(keys) == 2 and RUNPOD_FLAG in keys[1]:
            # Metadata cannot tell whether an existing switch is on. Do not
            # silently drop or re-enable it while updating an unrelated route.
            result['GPU_CONTROL_REUSE_HAS_RUNPOD_STAGE'] = 'true'
            keys[1] = keys[1] - {RUNPOD_FLAG}
        if (keys not in
                ([TRAINING_KEYS], [TRAINING_KEYS, {SANDBOX_FLAG}], [TRAINING_KEYS, PRICE_KEYS | {SANDBOX_FLAG}],
                 [TRAINING_KEYS, {SANDBOX_FLAG, 'GPU_CONTROL_BOUND_CONFIG'}],
                 [TRAINING_KEYS, PRICE_KEYS | {SANDBOX_FLAG, 'GPU_CONTROL_BOUND_CONFIG'}]) or
                any(name for _, name, _ in anonymous)):
            raise ValueError('unexpected_training_environment')
        if len(anonymous) == 2 and PRICE_KEYS.issubset(anonymous[1][2]):
            result['GPU_CONTROL_REUSE_HAS_QUOTE'] = 'true'
        result['GPU_CONTROL_REUSE_' + tag.upper()] = anonymous[0][0]
    for tag in ('read_only', 'quota', 'kernel_scope'):
        if bindings[f'_run_owner_kaggle_{tag}_worker']:
            raise ValueError('unexpected_kaggle_credentials')
    return result


def sites_build_pins(commit, api_image, training_image):
    # An old pin causes every owner stage to fail before its first sandbox.
    # Never print environment or credential bindings, or silently enable a lane.
    if not (isinstance(commit, str) and re.fullmatch('[a-f0-9]{40}', commit) and
            isinstance(api_image, str) and re.fullmatch(r'im-[A-Za-z0-9]{8,128}', api_image) and
            api_image == training_image):
        raise ValueError('deployed_stage_images_not_aligned')
    return {'OWNER_KAGGLE_STAGE_IMAGE_ID': training_image,
            'OWNER_RUNPOD_STAGE_IMAGE_ID': training_image,
            'OWNER_HF_ADAPTER_COMMIT': commit}


async def deployed_build_pins(commit):
    from modal.client import _Client
    from modal_proto import api_pb2 as p
    client = await _Client.from_env()
    images = []
    for tag in ('provider_adapter_api', 'custom_training_worker'):
        response = await client._stub.FunctionGet(p.FunctionGetRequest(
            app_name='gpu-control-provider-adapter', object_tag=tag, environment_name='main'))
        ranked, = response.function.ranked_functions
        images.append(ranked.function.image_id)
    return sites_build_pins(commit, *images)


async def read_bindings():
    # Internal metadata API, pinned by the deploy SDK version check.
    from modal.client import _Client
    from modal_proto import api_pb2 as p
    client = await _Client.from_env()
    bindings = {}
    for tag in ('provider_adapter_api', 'custom_training_worker', '_run_owner_kaggle_read_only_worker',
                '_run_owner_kaggle_quota_worker', '_run_owner_kaggle_kernel_scope_worker'):
        response = await client._stub.FunctionGet(p.FunctionGetRequest(
            app_name='gpu-control-provider-adapter', object_tag=tag, environment_name='main'))
        ranked, = response.function.ranked_functions
        bindings[tag] = []
        for sid in ranked.function.secret_ids:
            meta = (await client._stub.SecretGetInfo(p.SecretGetInfoRequest(secret_id=sid))).metadata
            if meta.environment_name != 'main':
                raise ValueError('unexpected_provider_environment')
            bindings[tag].append((sid, meta.name, meta.keys))
    return preserved_environment(bindings)


def select_runpod_stage(env, choice):
    if choice is None:
        if env.get('GPU_CONTROL_REUSE_HAS_RUNPOD_STAGE'):
            raise ValueError('explicit_runpod_stage_selection_required')
        return
    if choice not in ('enabled', 'disabled'):
        raise ValueError('invalid_runpod_stage_selection')
    env['GPU_CONTROL_REUSE_RUNPOD_STAGE'] = 'true' if choice == 'enabled' else 'false'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--execute', action='store_true', help='Deploy after the separate release gates pass')
    parser.add_argument('--preserve-main-kaggle', action='store_true',
                        help='Reuse existing main bindings and enable sandbox readback only')
    parser.add_argument('--refresh-owner-quote', action='store_true',
                        help='Apply reviewed hourly rates and their explicit expiry from the environment')
    parser.add_argument('--runpod-source-stage', choices=('enabled', 'disabled'),
                        help='Set only the reviewed owner RunPod CPU staging switch on the training worker')
    args = parser.parse_args()
    if args.runpod_source_stage and not args.preserve_main_kaggle:
        parser.error('RunPod source staging requires preserved main bindings')
    if args.refresh_owner_quote and not args.preserve_main_kaggle:
        parser.error('quote refresh requires preserved main bindings')
    with tempfile.TemporaryDirectory(prefix='gpu-control-provider-deploy-') as temp:
        source, digests = prepare_provider_snapshot(args.commit, temp)
        print(f'Prepared {len(digests)} committed provider files for {args.commit}', flush=True)
        if not args.execute and not args.preserve_main_kaggle:
            return
        import modal
        if modal.__version__ != '1.6.4' or 'runtime' not in inspect.signature(modal.Sandbox.create).parameters:
            raise ValueError('provider_deploy_sdk_mismatch')
        workspace = modal.Workspace.from_context()
        workspace.hydrate()
        if workspace.name != 'unjuno':
            raise ValueError('provider_deploy_workspace_mismatch')
        modal.App.lookup('gpu-control-provider-adapter', environment_name='main', create_if_missing=False)
        env = {k: v for k, v in os.environ.items() if not k.startswith('GPU_CONTROL_REUSE_')}
        if args.preserve_main_kaggle:
            from modal._utils.async_utils import synchronize_api
            async def bounded_read():
                return await asyncio.wait_for(read_bindings(), 60)
            env.update(synchronize_api(bounded_read)())
            select_runpod_stage(env, args.runpod_source_stage)
            if args.refresh_owner_quote:
                for key in PRICE_KEYS:
                    if not re.fullmatch(r'[1-9][0-9]{0,10}', env.get(key, '')):
                        raise ValueError('invalid_quote')
                import time
                now = int(time.time())
                if not now < int(env['OWNER_TRAINING_QUOTE_EXPIRES_AT']) <= now + 30 * 86400:
                    raise ValueError('invalid_quote_expiry')
                env['GPU_CONTROL_REUSE_REFRESH_QUOTE'] = 'true'
            elif env.get('GPU_CONTROL_REUSE_HAS_QUOTE'):
                raise ValueError('must_supply_reviewed_quote')
            print('Verified existing main provider bindings', flush=True)
            if not args.execute:
                return
        env['MODAL_IMAGE_BUILDER_VERSION'] = '2026.10'
        # Image metadata, never a user-provided plan or a credential.
        env['GPU_CONTROL_BUILD_COMMIT'] = args.commit
        subprocess.run([sys.executable, '-m', 'modal', 'deploy', '--env', 'main',
                        str(source / 'provider_adapter.py')], env=env, check=True)
        from modal._utils.async_utils import synchronize_api

        async def bounded_pins():
            return await asyncio.wait_for(deployed_build_pins(args.commit), 60)

        pins = synchronize_api(bounded_pins)()
        print('Compare existing Sites build pins before publishing. Admission stays unchanged.')
        for name, value in pins.items():
            print(f'{name}={value}', flush=True)


if __name__ == '__main__':
    main()
