"""Prepare pinned, verified owner source and locked wheels for RunPod.

This trusted CPU helper executes no repository code and contacts no provider.
The caller supplies the authenticated exact plan, verified stage marker,
private scratch and a deadline. Returned streams must be closed by the caller.
"""
import hashlib
import io
import json
import os
import re
import stat
import tempfile
import zipfile

from custom_training_backend import CustomTrainingBackend
from custom_training_dependencies import MAX_PACKAGES
from custom_training_plan import validate_custom_command, validate_output_paths
from owner_hf_source import _BoundedArchive
from owner_source_bundle import build_owner_source_bundle, check_deadline

MAX_WHEELS = 2 * 1024**3


def assemble_owner_runpod_inputs(*, objects, wheelhouse, plan, stage_binding, temporary_parent=None, deadline=None):
    check_deadline(deadline)
    if (not isinstance(plan,dict) or plan.get('provider')!='runpod_gpu' or
            plan.get('execution_kind')!='owner_selected_python' or
            not isinstance(plan.get('run_id'),str) or re.fullmatch(r'[a-f0-9]{32}',plan['run_id']) is None or
            not isinstance(plan.get('repository'),str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}',plan['repository']) is None or
            plan['repository'].split('/')[1] in ('.','..') or
            not isinstance(plan.get('commit'),str) or re.fullmatch(r'[a-f0-9]{40}',plan['commit']) is None or
            type(plan.get('runtime_seconds')) is not int or not 1<=plan['runtime_seconds']<=3000 or
            type(plan.get('max_cost_microusd')) is not int or not 1<=plan['max_cost_microusd']<=1_000_000):
        raise ValueError('invalid_runpod_plan')
    entrypoint=validate_custom_command(plan.get('command'),allow_arguments=True)
    manifest=plan.get('manifest')
    if (not isinstance(manifest,dict) or type(manifest.get('schema_version')) is not int or manifest['schema_version']!=1 or
            manifest.get('task') not in {'train','evaluate'} or manifest.get('python_version')!='3.12' or
            manifest.get('entrypoint')!=entrypoint or manifest.get('dependencies_lock')!=plan.get('dependencies_lock') or
            manifest.get('arguments',[])!=plan['command'][2:] or 'kaggle_runtime_packages' in manifest or
            not isinstance(manifest.get('gpu_profiles'),list) or not 1<=len(manifest['gpu_profiles'])<=2 or
            any(x not in ('T4','L4') for x in manifest['gpu_profiles']) or
            len(set(manifest['gpu_profiles']))!=len(manifest['gpu_profiles']) or
            plan.get('gpu_profile') not in {'T4','L4'} or plan['gpu_profile'] not in manifest['gpu_profiles']):
        raise ValueError('invalid_runpod_plan')
    validate_output_paths(manifest.get('outputs'),require_checkpoint=manifest['task']=='train')
    if (not CustomTrainingBackend.valid_runpod_stage_binding(stage_binding,plan) or
            stage_binding['wheelhouse_bytes']>MAX_WHEELS):
        raise ValueError('training_source_binding_mismatch')
    bundle=build_owner_source_bundle(objects,plan['commit'],
        **({'overlay':plan['experiment_overlay']} if 'experiment_overlay' in plan else {}))
    with zipfile.ZipFile(io.BytesIO(bundle['archive'])) as archive:
        lock_path=plan['dependencies_lock']
        if not {'.gpu-control/experiment.json',lock_path,entrypoint}.issubset(archive.namelist()):
            raise ValueError('training_source_binding_mismatch')
        if archive.getinfo('.gpu-control/experiment.json').file_size>8192 or archive.getinfo(lock_path).file_size>65536:
            raise ValueError('training_source_binding_mismatch')
        raw_manifest,raw_lock=archive.read('.gpu-control/experiment.json'),archive.read(lock_path)
        try: decoded=json.loads(raw_manifest)
        except (ValueError,UnicodeError) as exc: raise ValueError('training_source_binding_mismatch') from exc
        if (decoded!=manifest or hashlib.sha256(raw_manifest).hexdigest()!=plan['manifest_sha256'] or
                hashlib.sha256(raw_lock).hexdigest()!=plan['lock_sha256']):
            raise ValueError('training_source_binding_mismatch')
    wheel_fd=os.open(wheelhouse,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    stream=None
    try:
        names=sorted(os.listdir(wheel_fd))
        if (len(names) != stage_binding['wheelhouse_packages'] or len(names) > MAX_PACKAGES or
                any(re.fullmatch(r'[A-Za-z0-9_.+-]{1,251}\.whl',name) is None for name in names)):
            raise ValueError('invalid_wheelhouse')
        stream=tempfile.TemporaryFile(mode='w+b',dir=temporary_parent)
        hashes,total=[],0
        with zipfile.ZipFile(_BoundedArchive(stream,stage_binding['wheelhouse_bytes']+1024**2),
                             'w',compression=zipfile.ZIP_STORED,allowZip64=True) as archive:
            for name in names:
                fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=wheel_fd)
                with os.fdopen(fd,'rb') as src:
                    info=os.fstat(src.fileno())
                    if not stat.S_ISREG(info.st_mode) or not 1<=info.st_size<=1024**3:
                        raise ValueError('invalid_wheelhouse')
                    digest,size=hashlib.sha256(),0
                    with archive.open(name,'w',force_zip64=True) as dst:
                        while chunk:=src.read(1024*1024):
                            check_deadline(deadline)
                            size+=len(chunk); total+=len(chunk)
                            if size>info.st_size or total>stage_binding['wheelhouse_bytes']:
                                raise ValueError('wheelhouse_too_large')
                            digest.update(chunk);dst.write(chunk)
                    if size!=info.st_size: raise ValueError('wheelhouse_changed')
                    hashes.append(digest.hexdigest())
        canonical=hashlib.sha256('\n'.join(sorted(hashes)).encode('ascii')).hexdigest()
        if (canonical!=stage_binding['wheelhouse_sha256'] or total!=stage_binding['wheelhouse_bytes'] or
                len(names)!=stage_binding['wheelhouse_packages']):
            raise ValueError('training_source_binding_mismatch')
        archive_size=stream.tell();stream.seek(0);archive_digest=hashlib.sha256()
        while chunk:=stream.read(1024*1024):
            check_deadline(deadline);archive_digest.update(chunk)
        stream.seek(0)
        result={'repository':plan['repository'],'commit':plan['commit'],'manifest_sha256':plan['manifest_sha256'],
                'lock_sha256':plan['lock_sha256'],'wheelhouse_digest':canonical,
                'source':{'sha256':bundle['sha256'],'size_bytes':len(bundle['archive'])},
                'wheelhouse':{'sha256':archive_digest.hexdigest(),'size_bytes':archive_size}}
        complete,stream=stream,None
        return io.BytesIO(bundle['archive']),complete,result
    finally:
        os.close(wheel_fd)
        if stream is not None: stream.close()
