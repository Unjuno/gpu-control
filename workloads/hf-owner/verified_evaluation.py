"""Connect trusted HF staging to the restricted GPU broker, without a network listener.

The caller must supply an authenticated staging descriptor, independently
observed Space revision, current authorization and an exclusive one-shot lease.
No GPU credential, provider response or writable shared directory enters the child.
"""
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from custom_training_dependencies import validate_hashed_lock
from custom_training_plan import validate_output_paths
from owner_hf_evaluation import validate_owner_hf_evaluation
from owner_hf_input import no_additional_wheels, verified_owner_hf_input
from owner_hf_output_verify import encode_owner_hf_report, verify_owner_hf_output
from owner_hf_plan_binding import validate_owner_hf_plan_binding
from owner_kaggle_input import collect_owner_outputs
from owner_source_bundle import check_deadline, extract_owner_source_bundle
from tensor_worker import evaluate
from runtime_identity import runtime_identity
from child_policy import MAX_SCRATCH_DIRS, MAX_SCRATCH_FILES


def _allocate_outputs(output, declared):
    """Create only plan-bound destinations before starting untrusted code."""
    validate_output_paths(declared, require_checkpoint=False)
    slots, dirs = set(), {output}
    for name in declared:
        parts = name.split('/')
        if parts[0].lower() in ('checkpoint', 'checkpoints'):
            parts = parts[1:]
        elif name != 'metrics.json' and parts[0] != 'artifacts':
            raise ValueError('unsupported_tensor_output')
        if not parts:
            raise ValueError('unsupported_tensor_output')
        dest = output.joinpath(*parts)
        if dest in slots or len(slots) >= MAX_SCRATCH_FILES:
            raise ValueError('duplicate_tensor_output')
        slots.add(dest)
        dirs.update(dest.parents[:len(parts)-1])
    if len(dirs) > MAX_SCRATCH_DIRS or slots.intersection(dirs):
        raise ValueError('invalid_tensor_directories')
    output.mkdir(mode=0o700, exist_ok=False)
    for dest in slots:
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        dest.touch(mode=0o600, exist_ok=False)
    return slots


def _bind_files(source, verified, plan, deadline):
    manifest = plan['manifest']
    path = source/'.gpu-control'/'experiment.json'
    if not path.is_file() or path.stat().st_size > 8192:
        raise ValueError('invalid_manifest')
    raw = path.read_bytes()
    if (hashlib.sha256(raw).hexdigest() != plan['manifest_sha256'] or
            json.loads(raw) != manifest or manifest.get('entrypoint') != plan['command'][1] or
            manifest.get('schema_version') != 1 or manifest.get('entrypoint_module') or
            manifest.get('python_version') != f'{sys.version_info.major}.{sys.version_info.minor}'):
        raise ValueError('manifest_mismatch')
    lock_name = manifest.get('dependencies_lock')
    if (not isinstance(lock_name, str) or lock_name != plan.get('dependencies_lock') or
            not lock_name.endswith('.lock') or len(lock_name)>240 or any(
                part in ('.','..') or not re.fullmatch('[A-Za-z0-9_.-]+',part) for part in lock_name.split('/'))):
        raise ValueError('invalid_lock_path')
    lock = source / lock_name
    packages = validate_hashed_lock(lock, allow_empty=no_additional_wheels(plan))
    if hashlib.sha256(lock.read_bytes()).hexdigest() != plan['lock_sha256']:
        raise ValueError('lock_mismatch')
    # Never run a package installer in the parent. Only the restricted
    # interpreter can import these locked, zip-importable pure Python wheels.
    runtime = source/'.hf-runtime'
    runtime.mkdir(mode=0o700,exist_ok=False)
    for wheel in verified.glob('*.whl'):
        check_deadline(deadline)
        match = re.fullmatch(r'([A-Za-z0-9_.]+)-([A-Za-z0-9_.+!]+)-py3-none-any\.whl', wheel.name)
        if not match:
            raise ValueError('unsupported_tensor_wheel')
        item = packages.pop(re.sub(r'[-_.]+','-', match[1]).lower(), None)
        with wheel.open('rb') as data:
            digest = hashlib.file_digest(data, 'sha256').hexdigest()
        if not item or item['version'] != match[2] or digest not in item['hashes']:
            raise ValueError('unbound_tensor_wheel')
        os.link(wheel, runtime/wheel.name, follow_symlinks=False)
    if packages:
        raise ValueError('missing_tensor_wheels')
    if plan.get('checkpoint_source') is not None:
        os.link(verified/'checkpoint.pt',runtime/'checkpoint.pt',follow_symlinks=False)


def validate_target(descriptor, plan, *, owner, saved_plan_json, plan_fingerprint,
                    space_revision, work_root, output_dir):
    validate_owner_hf_plan_binding(owner,plan_fingerprint,saved_plan_json,plan)
    root, output = validate_owner_hf_evaluation(descriptor,plan,work_root=work_root,output_dir=output_dir)
    if (not isinstance(space_revision,str) or not re.fullmatch('[a-f0-9]{40}',space_revision) or
            space_revision != plan.get('expected_space_revision') or plan.get('accelerator') != 'ZeroGPU' or
            type(plan.get('gpu_count')) is not int or plan['gpu_count'] != 1):
        raise ValueError('invalid_tensor_target')
    if (plan.get('image_digest') != runtime_identity() or
            plan.get('provider_resource_id') != 'gpu-control-provider-adapter/owner_hf_evaluation' or
            type(plan.get('max_cost_microusd')) is not int or plan['max_cost_microusd'] != 0 or
            not isinstance(plan.get('control_plane_sha'),str) or
            not re.fullmatch('[a-f0-9]{40}',plan['control_plane_sha'])):
        raise ValueError('unbound_tensor_runtime')
    return root, output


def evaluate_verified_input(stream, descriptor, plan, *, owner, saved_plan_json, plan_fingerprint,
                            space_revision, work_root, output_dir, schedule=None):
    start = time.monotonic()
    root, output = validate_target(descriptor, plan, owner=owner, saved_plan_json=saved_plan_json,
                                   plan_fingerprint=plan_fingerprint, space_revision=space_revision,
                                   work_root=work_root, output_dir=output_dir)
    deadline = start + plan['runtime_seconds']
    paths = validate_output_paths(plan['manifest'].get('outputs'),require_checkpoint=False)
    with verified_owner_hf_input(stream,descriptor,temporary_parent=root,deadline=deadline) as verified:
        with tempfile.TemporaryDirectory(dir=root) as stage:
            source = Path(stage)/'source'
            extract_owner_source_bundle((verified/'source.zip').read_bytes(),descriptor['source_sha256'],
                                        source,deadline=deadline)
            _bind_files(source,verified,plan,deadline)
            check_deadline(deadline)
            slots = _allocate_outputs(output, plan['manifest']['outputs'])
            call = (source, output, plan['command'][1], plan['command'][2:])
            if schedule is None:
                evidence = evaluate(*call, deadline=deadline)
            else:
                evidence = schedule(*call, deadline, plan['runtime_seconds'])
    check_deadline(deadline)
    # Restore absent optional outputs after the restricted child has exited.
    for slot in slots:
        if slot.lstat().st_size == 0:
            slot.unlink()
    result = collect_owner_outputs({'state':'succeeded','exit_code':0,'output':'','output_truncated':False,
                                    'gpu_activity_seen':False},output,paths,require_checkpoint=False,
                                   declared_outputs=plan['manifest']['outputs'])
    report = encode_owner_hf_report(result)
    verify_owner_hf_output(output,report,plan=plan)
    check_deadline(deadline)
    # Keep parent operation evidence separate from the untrusted model report.
    return report, {**evidence, 'run_id':plan['run_id'], 'plan_fingerprint':plan_fingerprint,
                    'space_revision':space_revision, 'report_sha256':hashlib.sha256(report).hexdigest()}
