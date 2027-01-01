"""Connect a verified owner source snapshot to the fixed Sites staging route.

The caller authenticates the dispatcher, supplies a private work directory and
enforces a process deadline. This helper never executes repository code and
does not start a RunPod job. An ambiguous upload must not be retried blindly.
"""
import hashlib
import re

from canonical_json import canonical_json_bytes
from custom_training_dependencies import runpod_wheel_limit, RUNPOD_LEGACY_WHEELHOUSE
from owner_hf_plan_binding import validate_owner_hf_plan_binding
from owner_runpod_source import assemble_owner_runpod_inputs
from owner_runpod_stage_transport import OwnerRunpodStageTransport
from owner_source_bundle import check_deadline


def describe_owner_runpod_bundle(*, objects, wheelhouse, plan, stage_binding, owner,
                                 plan_fingerprint, saved_plan_json, temporary_parent=None,
                                 deadline=None):
    """Describe the exact inputs before issuing a one-use staging credential.

    This is a trusted CPU-only preparation step. The later upload independently
    rebuilds and verifies the inputs against the resulting worker plan.
    """
    validate_owner_hf_plan_binding(owner, plan_fingerprint, saved_plan_json, plan)
    source = packaged = None
    try:
        source, packaged, metadata = assemble_owner_runpod_inputs(
            objects=objects, wheelhouse=wheelhouse, plan=plan, stage_binding=stage_binding,
            temporary_parent=temporary_parent, deadline=deadline)
        return metadata
    finally:
        if source is not None:
            source.close()
        if packaged is not None:
            packaged.close()


def stage_owner_runpod_bundle(*,objects,wheelhouse,plan,stage_binding,owner,plan_fingerprint,
                              saved_plan_json,worker_plan,worker_fingerprint,key,temporary_parent=None,
                              deadline=None,transport_factory=OwnerRunpodStageTransport):
    validate_owner_hf_plan_binding(owner,plan_fingerprint,saved_plan_json,plan)
    if (not isinstance(worker_plan,dict) or not callable(transport_factory) or
            not isinstance(key,bytes) or len(key)!=32 or not isinstance(worker_fingerprint,str) or
            re.fullmatch(r'[a-f0-9]{64}',worker_fingerprint) is None or
            hashlib.sha256(canonical_json_bytes(worker_plan)).hexdigest()!=worker_fingerprint):
        raise ValueError('invalid_owner_runpod_stage')
    source=packaged=transport=None
    try:
        source,packaged,metadata=assemble_owner_runpod_inputs(objects=objects,wheelhouse=wheelhouse,plan=plan,
            stage_binding=stage_binding,temporary_parent=temporary_parent,deadline=deadline)
        manifest=plan['manifest']
        required={'schema_version','run_id','owner_binding_sha256','repository','commit','source_sha256',
          'manifest_sha256','dependencies_lock','lock_sha256','wheelhouse_sha256','entrypoint','arguments',
          'outputs','gpu','runtime_seconds','max_cost_microusd','image_digest','expires_at'}
        if (set(worker_plan)!=required or type(worker_plan['schema_version']) is not int or worker_plan['schema_version']!=1 or
                worker_plan['run_id']!=plan['run_id'] or
                worker_plan['owner_binding_sha256']!=hashlib.sha256(owner.encode('utf-8')).hexdigest() or
                worker_plan['repository']!=plan['repository'] or worker_plan['commit']!=plan['commit'] or
                worker_plan['source_sha256']!=metadata['source']['sha256'] or
                worker_plan['manifest_sha256']!=plan['manifest_sha256'] or
                worker_plan['dependencies_lock']!=plan['dependencies_lock'] or worker_plan['lock_sha256']!=plan['lock_sha256'] or
                worker_plan['wheelhouse_sha256']!=metadata['wheelhouse_digest'] or
                worker_plan['entrypoint']!=manifest['entrypoint'] or worker_plan['arguments']!=manifest.get('arguments',[]) or
                worker_plan['outputs']!=manifest['outputs'] or worker_plan['gpu']!=plan['gpu_profile'] or
                worker_plan['runtime_seconds']!=plan['runtime_seconds'] or worker_plan['max_cost_microusd']!=plan['max_cost_microusd'] or
                worker_plan['image_digest']!=plan['image_digest'] or type(worker_plan['expires_at']) is not int or
                worker_plan['expires_at']<1):
            raise ValueError('invalid_owner_runpod_stage')
        options={'large_inputs':True} if runpod_wheel_limit(plan) > RUNPOD_LEGACY_WHEELHOUSE else {}
        transport=transport_factory(key,worker_plan,worker_fingerprint,**options)
        for kind,stream in (('source',source),('wheelhouse',packaged)):
            check_deadline(deadline)
            entry=metadata[kind]
            if transport.upload(kind,stream,entry['size_bytes'],entry['sha256']) is not True:
                return {'state':'uncertain','stage':kind}
        return {'state':'staged','source_sha256':metadata['source']['sha256'],
                'wheelhouse_sha256':metadata['wheelhouse']['sha256']}
    finally:
        if transport is not None: transport.close()
        if source is not None: source.close()
        if packaged is not None: packaged.close()
