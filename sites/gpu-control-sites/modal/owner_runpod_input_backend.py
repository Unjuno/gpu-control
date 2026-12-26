"""Start once and recover fixed RunPod input preparation by its exact identity.

An authenticated caller must reserve the budget and durably claim each phase
before start. This backend does not create or submit a RunPod GPU job.
"""
import json
import re
import stat
from pathlib import Path

from custom_training_backend import CustomTrainingBackend
from custom_training_dependencies import runpod_wheel_limit
from custom_training_sandbox import create_owner_runpod_input_sandbox, create_owner_runpod_source_sandbox
from owner_hf_plan_binding import validate_owner_hf_plan_binding
from owner_runpod_source_contract import validate_request

_H64 = re.compile(r'^[a-f0-9]{64}$')


def _run_directories_absent(run_id, roots=(Path('/source-store'), Path('/checkpoint-store'))):
    # Caller must already have waited for the tagged sandbox and reloaded
    # both Volumes. Missing mounts, errors and dangling symlinks are not proof.
    if not isinstance(run_id, str) or re.fullmatch(r'[0-9a-f]{32}', run_id) is None:
        return False
    for root in roots:
        try:
            if not stat.S_ISDIR(root.lstat().st_mode):
                return False
        except OSError:
            return False
        try:
            (root / run_id).lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return False
        return False
    return True


def _identity(request):
    if not isinstance(request, dict) or request.get('mode') not in ('describe', 'upload'):
        raise ValueError('invalid_runpod_input_identity')
    plan = request.get('plan')
    validate_owner_hf_plan_binding(request.get('owner'), request.get('plan_fingerprint'),
                                   request.get('saved_plan_json'), plan)
    if plan.get('provider') != 'runpod_gpu' or plan.get('execution_kind') != 'owner_selected_python':
        raise ValueError('invalid_runpod_input_identity')
    run, mode = plan['run_id'], request['mode']
    tags = {'gpu-control-run': run, 'gpu-control-operation': f'runpod_input_{mode}',
            'gpu-control-plan': request['plan_fingerprint']}
    if mode == 'upload':
        worker = request.get('worker_fingerprint')
        if not isinstance(worker, str) or _H64.fullmatch(worker) is None:
            raise ValueError('invalid_runpod_input_identity')
        tags['gpu-control-worker'] = worker
    return f'owner-runpod-input-{mode}-{run}', tags


def _safe_result(value, request):
    if not isinstance(value, dict):
        raise ValueError('invalid_runpod_input_result')
    if request['mode'] == 'upload':
        if value == {'state': 'uncertain', 'stage': 'source'} or value == {'state': 'uncertain', 'stage': 'wheelhouse'}:
            return value
        if (set(value) != {'state', 'source_sha256', 'wheelhouse_sha256'} or value['state'] != 'staged' or
                any(not isinstance(value[k], str) or _H64.fullmatch(value[k]) is None
                    for k in ('source_sha256', 'wheelhouse_sha256')) or
                value['source_sha256'] != request['worker_plan']['source_sha256']):
            raise ValueError('invalid_runpod_input_result')
        return value
    if set(value) != {'state', 'metadata'} or value['state'] != 'described' or not isinstance(value['metadata'], dict):
        raise ValueError('invalid_runpod_input_result')
    metadata, plan = value['metadata'], request['plan']
    if (set(metadata) != {'repository', 'commit', 'manifest_sha256', 'lock_sha256', 'wheelhouse_digest', 'source', 'wheelhouse'} or
            any(metadata[k] != plan[k] for k in ('repository', 'commit', 'manifest_sha256', 'lock_sha256')) or
            metadata['wheelhouse_digest'] != request['stage_binding']['wheelhouse_sha256']):
        raise ValueError('invalid_runpod_input_result')
    for kind, limit in (('source', 68 * 1024**2), ('wheelhouse', runpod_wheel_limit(plan) + 1024**2)):
        item = metadata[kind]
        if (not isinstance(item, dict) or set(item) != {'sha256', 'size_bytes'} or
                not isinstance(item['sha256'], str) or _H64.fullmatch(item['sha256']) is None or
                type(item['size_bytes']) is not int or not 1 <= item['size_bytes'] <= limit):
            raise ValueError('invalid_runpod_input_result')
    return value


class OwnerRunpodInputBackend:
    def __init__(self, *, app, image, source_volume, create, lookup, checkpoint_volume=None,
                 reload_source=None, reload_output=None):
        self.app, self.image, self.source_volume, self.create, self.lookup = app, image, source_volume, create, lookup
        self.checkpoint_volume = checkpoint_volume
        self.reload_source, self.reload_output = reload_source, reload_output

    def start_source(self, request, *, claim, source_token=None):
        validate_request(request)
        if not callable(claim) or claim() is not True:
            return {'state': 'uncertain'}
        try:
            create_owner_runpod_source_sandbox(request, app=self.app, image=self.image,
                source_volume=self.source_volume, checkpoint_volume=self.checkpoint_volume,
                create=self.create, source_token=source_token)
            return {'state': 'preparing'}
        except Exception:
            return {'state': 'uncertain'}

    def inspect_source(self, request):
        plan = validate_request(request)
        tags = {'gpu-control-run': plan['run_id'], 'gpu-control-operation': 'runpod_source',
                'gpu-control-plan': request['plan_fingerprint'], 'gpu-control-commit': plan['commit']}
        try:
            sandbox = self.lookup('owner-runpod-source-' + plan['run_id'])
            if sandbox is None or any(sandbox.get_tags().get(k) != v for k, v in tags.items()):
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            code = sandbox.poll()
            if code is None:
                return {'state': 'preparing'}
            if type(code) is not int or code != 0:
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            sandbox_id = sandbox.object_id
            if (not isinstance(sandbox_id, str) or re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id) is None or
                    not callable(self.reload_source) or not callable(self.reload_output)):
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            sandbox.terminate(wait=True)
            if (sandbox.poll() != code or sandbox.object_id != sandbox_id or
                    any(sandbox.get_tags().get(k) != v for k, v in tags.items())):
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            self.reload_source()
            self.reload_output()
            raw = sandbox.stdout.read()
            if not isinstance(raw, str) or len(raw.encode('utf-8')) > 4096:
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            result = json.loads(raw)
            if result == {'state':'blocked', 'reason':'RUNPOD_DEPENDENCY_SIZE_EXCEEDED'}:
                if _run_directories_absent(plan['run_id']):
                    return result
                return {'state':'uncertain', 'cleanup':'unknown'}
            binding = result.get('binding') if isinstance(result, dict) else None
            if (not isinstance(result, dict) or set(result) != {'state', 'binding'} or
                    result['state'] != 'source_ready' or not isinstance(binding, dict) or
                    set(binding) != {'commit', 'manifest_sha256', 'lock_sha256', 'dependencies_lock',
                                     'entrypoint', 'wheelhouse_sha256', 'wheelhouse_packages', 'wheelhouse_bytes'} or
                    not CustomTrainingBackend.valid_runpod_stage_binding(binding, plan)):
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            return {**result, 'cleanup': 'unknown',
                    'stage_stop':{'sandbox_id':sandbox_id,'commit':plan['commit'],'exit_code':code}}
        except Exception:
            return {'state': 'uncertain', 'cleanup': 'unknown'}

    def start(self, request, *, claim, stage_secret=None):
        _identity(request)
        if not callable(claim) or claim() is not True:
            return {'state': 'uncertain'}
        try:
            create_owner_runpod_input_sandbox(request, app=self.app, image=self.image,
                source_volume=self.source_volume, create=self.create, stage_secret=stage_secret)
            return {'state': 'preparing'}
        except Exception:
            # An ambiguous creation must be recovered by name, never retried.
            return {'state': 'uncertain'}

    def inspect(self, request):
        name, expected_tags = _identity(request)
        try:
            sandbox = self.lookup(name)
            if sandbox is None or any(sandbox.get_tags().get(k) != v for k, v in expected_tags.items()):
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            code = sandbox.poll()
            if code is None:
                return {'state': 'preparing'}
            if type(code) is not int or code != 0:
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            sandbox_id = sandbox.object_id
            if not isinstance(sandbox_id, str) or re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id) is None:
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            sandbox.terminate(wait=True)
            if (sandbox.poll() != code or sandbox.object_id != sandbox_id or
                    any(sandbox.get_tags().get(k) != v for k, v in expected_tags.items())):
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            raw = sandbox.stdout.read()
            if not isinstance(raw, str) or len(raw.encode('utf-8')) > 4096:
                return {'state': 'uncertain', 'cleanup': 'unknown'}
            result = _safe_result(json.loads(raw), request)
            # Terminal exit is not proof that all provider resources are released.
            return {**result, 'cleanup': 'unknown',
                    'stage_stop':{'sandbox_id':sandbox_id,'commit':request['plan']['commit'],'exit_code':code}}
        except Exception:
            return {'state': 'uncertain', 'cleanup': 'unknown'}
