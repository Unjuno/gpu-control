"""Prepare pinned inputs for a future isolated ZeroGPU evaluator.

This creates no Space, sends no source, runs no user code, and proves no
provider isolation. The caller must authenticate and bind the owner and plan.
The returned private temporary stream must be closed by the trusted caller.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time
import zipfile

from custom_training_backend import CustomTrainingBackend
from custom_training_dependencies import MAX_PACKAGES, MAX_WHEELHOUSE_BYTES
from custom_training_plan import validate_custom_command, validate_output_paths
from owner_source_bundle import build_owner_source_bundle, check_deadline
from owner_hf_checkpoint import owned_kaggle_checkpoint, owned_kaggle_hub_checkpoint, owned_modal_checkpoint


def assemble_owner_hf_inputs_from_modal(*, owner, objects, wheelhouse, plan, stage_binding,
                                        source_plan, source_receipt, checkpoint_root, reload_output):
    """Package a verified Modal checkpoint from a trusted owner-bound receipt."""
    with owned_modal_checkpoint(owner=owner, evaluation_plan=plan, source_plan=source_plan,
                                source_receipt=source_receipt, checkpoint_root=checkpoint_root,
                                reload_output=reload_output) as (checkpoint, descriptor):
        return assemble_owner_hf_inputs(objects=objects, wheelhouse=wheelhouse, plan=plan,
            stage_binding=stage_binding, checkpoint_stream=checkpoint, checkpoint_descriptor=descriptor)


def assemble_owner_hf_inputs_from_kaggle(*, owner, objects, wheelhouse, plan, stage_binding,
                                         source_plan, source_receipt, account, read_page,
                                         consume_page_budget, temporary_parent, deadline):
    """Package a bound Kaggle checkpoint after a full independent hash check."""
    with owned_kaggle_checkpoint(owner=owner, evaluation_plan=plan, source_plan=source_plan,
            source_receipt=source_receipt, account=account, read_page=read_page,
            consume_page_budget=consume_page_budget, temporary_parent=temporary_parent,
            deadline=deadline) as (checkpoint, descriptor):
        return assemble_owner_hf_inputs(objects=objects, wheelhouse=wheelhouse, plan=plan,
            stage_binding=stage_binding, checkpoint_stream=checkpoint, checkpoint_descriptor=descriptor,
            temporary_parent=temporary_parent,deadline=deadline)


def assemble_owner_hf_inputs_from_kaggle_export(*, owner, objects, wheelhouse, plan, stage_binding,
                                                source_plan, source_receipt, account, export_receipt,
                                                artifact_store, temporary_parent, deadline):
    """Package a previously verified private Hub export of an owned Kaggle run."""
    if (temporary_parent is None or Path(temporary_parent).is_symlink() or not Path(temporary_parent).is_dir() or
            not isinstance(deadline,(int,float)) or isinstance(deadline,bool) or
            not time.monotonic() < deadline <= time.monotonic()+3600):
        raise ValueError('invalid_hf_work_limits')
    check_deadline(deadline)
    with owned_kaggle_hub_checkpoint(owner=owner,evaluation_plan=plan,source_plan=source_plan,
            source_receipt=source_receipt,account=account,export_receipt=export_receipt,
            artifact_store=artifact_store,deadline=deadline,temporary_parent=temporary_parent) as (checkpoint,descriptor):
        return assemble_owner_hf_inputs(objects=objects,wheelhouse=wheelhouse,plan=plan,
            stage_binding=stage_binding,checkpoint_stream=checkpoint,checkpoint_descriptor=descriptor,
            temporary_parent=temporary_parent,deadline=deadline)


def assemble_owner_hf_inputs(*, objects, wheelhouse, plan, stage_binding, checkpoint_stream=None,
                             checkpoint_descriptor=None, temporary_parent=None, deadline=None):
    """Return private inputs; caller binds any checkpoint to an owned run.

    The optional checkpoint digest is checked against streamed bytes here. It
    does not establish who owns the checkpoint or whether it is safe to load.
    The trusted caller must supply a run-bound descriptor, private scratch with
    a size quota, and a hard deadline before using this helper in a provider.
    """
    check_deadline(deadline)
    if (not isinstance(plan, dict) or plan.get('provider') != 'huggingface_space' or
            plan.get('execution_kind') != 'owner_selected_python' or
            not isinstance(plan.get('run_id'), str) or re.fullmatch(r'[a-f0-9]{32}', plan['run_id']) is None or
            not isinstance(plan.get('commit'), str) or re.fullmatch(r'[0-9a-f]{40}', plan['commit']) is None or
            plan.get('paid_fallback_allowed') is not False or type(plan.get('provider_max_cost_microusd')) is not int or
            plan['provider_max_cost_microusd'] != 0 or type(plan.get('runtime_seconds')) is not int or
            not 1 <= plan['runtime_seconds'] <= 60):
        raise ValueError('invalid_hf_evaluation_plan')
    entrypoint = validate_custom_command(plan.get('command'), allow_arguments=True)
    manifest = plan.get('manifest')
    if (not isinstance(manifest, dict) or type(manifest.get('schema_version')) is not int or
            manifest['schema_version'] != 1 or manifest.get('task') != 'evaluate' or
            manifest.get('python_version') != '3.12' or manifest.get('entrypoint') != entrypoint or
            manifest.get('dependencies_lock') != plan.get('dependencies_lock') or
            plan['command'][2:] != manifest.get('arguments', []) or
            'kaggle_runtime_packages' in manifest):
        raise ValueError('invalid_hf_evaluation_plan')
    validate_output_paths(manifest.get('outputs'), require_checkpoint=False)
    if not CustomTrainingBackend._valid_stage_binding(stage_binding, plan):
        raise ValueError('training_source_binding_mismatch')
    if (checkpoint_stream is None) != (checkpoint_descriptor is None):
        raise ValueError('invalid_hf_checkpoint_descriptor')
    if checkpoint_descriptor is not None and (not isinstance(checkpoint_descriptor, dict) or
            set(checkpoint_descriptor) != {'size_bytes', 'sha256'} or
            type(checkpoint_descriptor['size_bytes']) is not int or
            not 1 <= checkpoint_descriptor['size_bytes'] <= 1024**3 or
            not isinstance(checkpoint_descriptor['sha256'], str) or
            re.fullmatch(r'[a-f0-9]{64}', checkpoint_descriptor['sha256']) is None):
        raise ValueError('invalid_hf_checkpoint_descriptor')
    bundle = build_owner_source_bundle(objects, plan['commit'],
        **({'overlay':plan['experiment_overlay']} if 'experiment_overlay' in plan else {}))
    with zipfile.ZipFile(io.BytesIO(bundle['archive'])) as archive:
        lock_path = plan['dependencies_lock']
        if not {'.gpu-control/experiment.json', lock_path, entrypoint}.issubset(archive.namelist()):
            raise ValueError('training_source_binding_mismatch')
        if (archive.getinfo('.gpu-control/experiment.json').file_size > 8192 or
                archive.getinfo(lock_path).file_size > 65536):
            raise ValueError('training_source_binding_mismatch')
        raw_manifest, raw_lock = archive.read('.gpu-control/experiment.json'), archive.read(lock_path)
        try:
            actual_manifest = json.loads(raw_manifest)
        except (ValueError, UnicodeError) as exc:
            raise ValueError('training_source_binding_mismatch') from exc
        if (actual_manifest != manifest or hashlib.sha256(raw_manifest).hexdigest() != plan['manifest_sha256'] or
                hashlib.sha256(raw_lock).hexdigest() != plan['lock_sha256']):
            raise ValueError('training_source_binding_mismatch')
    wheel_fd = os.open(wheelhouse, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    stream = None
    try:
        names = sorted(os.listdir(wheel_fd))
        if not 1 <= len(names) <= MAX_PACKAGES or any(
                re.fullmatch(r'[A-Za-z0-9_.+-]{1,251}\.whl', name) is None for name in names):
            raise ValueError('invalid_wheelhouse')
        # TemporaryFile is private and unlinked; no shared output path can be
        # swapped during writing or cleanup. It can hold large wheels on disk.
        stream = tempfile.TemporaryFile(mode='w+b',dir=temporary_parent)
        hashes, total = [], 0
        with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as output:
            output.writestr('source.zip', bundle['archive'])
            if checkpoint_descriptor is not None:
                digest, checkpoint_size = hashlib.sha256(), 0
                with output.open('checkpoint.pt', 'w', force_zip64=True) as destination:
                    while chunk := checkpoint_stream.read(1024 * 1024):
                        check_deadline(deadline)
                        if not isinstance(chunk, bytes) or len(chunk) > 1024 * 1024:
                            raise ValueError('invalid_hf_checkpoint')
                        checkpoint_size += len(chunk)
                        if checkpoint_size > checkpoint_descriptor['size_bytes']:
                            raise ValueError('hf_checkpoint_size_mismatch')
                        digest.update(chunk)
                        destination.write(chunk)
                if checkpoint_size != checkpoint_descriptor['size_bytes'] or digest.hexdigest() != checkpoint_descriptor['sha256']:
                    raise ValueError('hf_checkpoint_digest_mismatch')
            for name in names:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=wheel_fd)
                with os.fdopen(fd, 'rb') as source:
                    info = os.fstat(source.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_size < 1:
                        raise ValueError('invalid_wheelhouse')
                    digest, size = hashlib.sha256(), 0
                    with output.open('wheels/' + name, 'w', force_zip64=True) as destination:
                        while chunk := source.read(1024 * 1024):
                            check_deadline(deadline)
                            size += len(chunk)
                            total += len(chunk)
                            if size > info.st_size or total > MAX_WHEELHOUSE_BYTES:
                                raise ValueError('wheelhouse_too_large')
                            digest.update(chunk)
                            destination.write(chunk)
                    if size != info.st_size:
                        raise ValueError('wheelhouse_changed')
                    hashes.append(digest.hexdigest())
        actual = hashlib.sha256('\n'.join(sorted(hashes)).encode('ascii')).hexdigest()
        check_deadline(deadline)
        if (actual != stage_binding['wheelhouse_sha256'] or total != stage_binding['wheelhouse_bytes'] or
                len(names) != stage_binding['wheelhouse_packages']):
            raise ValueError('training_source_binding_mismatch')
        size = stream.tell()
        stream.seek(0)
        result = {'run_id':plan['run_id'], 'commit':plan['commit'], 'source_sha256':bundle['sha256'],
                  'source_size_bytes':len(bundle['archive']), 'input_size_bytes':size,
                  'manifest_sha256':plan['manifest_sha256'], 'lock_sha256':plan['lock_sha256'],
                  'wheelhouse_sha256':actual, 'wheelhouse_bytes':total, 'wheelhouse_packages':len(names)}
        if checkpoint_descriptor is not None:
            result['checkpoint'] = dict(checkpoint_descriptor)
        completed, stream = stream, None
        return completed, result
    finally:
        os.close(wheel_fd)
        if stream is not None:
            stream.close()
