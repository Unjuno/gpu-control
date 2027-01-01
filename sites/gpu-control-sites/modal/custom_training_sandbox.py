"""Private adapter for an already validated and budget-reserved training plan.

The caller must enforce authenticated ownership, durable dispatch claims,
current price and budget, trusted image identity, and source staging. This
module deliberately accepts no credentials and creates no public endpoint.
"""
import re
from custom_training_fetch import valid_source_token

from custom_training_plan import validate_custom_command


def create_training_sandbox(plan, *, app, image, source_volume, checkpoint_volume, create,
                            expected_manifest_sha256, expected_lock_sha256, lock_path):
    required = {"run_id", "commit", "command", "runtime_seconds", "gpu", "python_version",
                "manifest_sha256", "lock_sha256", "dependencies_lock"}
    if not isinstance(plan, dict) or set(plan) != required:
        raise ValueError("invalid_sandbox_plan")
    run_id, commit, command = plan["run_id"], plan["commit"], plan["command"]
    runtime = plan["runtime_seconds"]
    if (not isinstance(run_id, str) or re.fullmatch(r"[a-f0-9]{32}", run_id) is None or
            not isinstance(commit, str) or re.fullmatch(r"[a-f0-9]{40}", commit) is None or
            type(runtime) is not int or not 120 <= runtime <= 3000 or plan["gpu"] not in {"T4", "L4"} or
            plan["python_version"] not in {"3.11", "3.12"}):
        raise ValueError("invalid_sandbox_plan")
    try:
        validate_custom_command(command)
    except ValueError as exc:
        raise ValueError("invalid_sandbox_plan") from exc
    if (plan["manifest_sha256"] != expected_manifest_sha256 or
            plan["lock_sha256"] != expected_lock_sha256 or
            plan["dependencies_lock"] != lock_path):
        raise ValueError("training_source_binding_mismatch")
    # Source and output mounts are scoped to the run. No shared checkpoint
    # root or provider credentials enter the workload's security boundary.
    return create("python", "/opt/gpu-control/custom_sandbox_entrypoint.py",
                  app=app, image=image, name=f"custom-training-{run_id}",
                  # Modal only supports GPU Sandboxes on gVisor. Keep this
                  # explicit so a future SDK default cannot select a different
                  # runtime for user-controlled source code.
                  runtime="gvisor", gpu=plan["gpu"], cpu=(2, 2), memory=(8192, 8192), timeout=runtime,
                  block_network=True,
                  volumes={"/source-store": source_volume.with_mount_options(sub_path=f"/{run_id}", read_only=True),
                           "/output": checkpoint_volume.with_mount_options(sub_path=f"/{run_id}")},
                  env={"GPU_CONTROL_COMMIT": commit,
                       "GPU_CONTROL_RUN_ID": run_id,
                       "GPU_CONTROL_ENTRYPOINT": command[1],
                       "GPU_CONTROL_PYTHON_VERSION": plan["python_version"],
                       "GPU_CONTROL_MANIFEST_SHA256": expected_manifest_sha256,
                       "GPU_CONTROL_LOCK_SHA256": expected_lock_sha256,
                       "GPU_CONTROL_DEPENDENCIES_LOCK": lock_path,
                       "GPU_CONTROL_WHEELHOUSE": "/source-store/wheelhouse",
                       "GPU_CONTROL_GPU_PROFILE": plan["gpu"],
                       "GPU_CONTROL_RUNTIME_SECONDS": str(runtime)})


def create_training_stage_sandbox(plan, *, app, image, source_volume, checkpoint_volume,
                                  create, source_token=None):
    """Create a deterministic, CPU-only sandbox for fixed source staging."""
    if (not isinstance(plan, dict) or
            not isinstance(plan.get("run_id"), str) or re.fullmatch(r"[a-f0-9]{32}", plan["run_id"]) is None or
            not isinstance(plan.get("repository"), str) or
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", plan["repository"]) is None or
            not isinstance(plan.get("commit"), str) or re.fullmatch(r"[0-9a-f]{40}", plan["commit"]) is None):
        raise ValueError("invalid_stage_plan")
    if source_token is not None and not valid_source_token(source_token):
        raise ValueError("invalid_source_token")
    env = {"GPU_CONTROL_REPOSITORY": plan["repository"], "GPU_CONTROL_COMMIT": plan["commit"],
           "GPU_CONTROL_RUN_ID": plan["run_id"]}
    if source_token is not None:
        # Only the fixed trusted staging program receives this short-lived,
        # exact-repository installation token. The GPU Sandbox never does.
        env["GPU_CONTROL_SOURCE_TOKEN"] = source_token
    return create("python", "/root/site-modal/custom_training_stage_entrypoint.py",
                  app=app, image=image, name=f"custom-training-stage-{plan['run_id']}",
                  runtime="gvisor", cpu=(1, 1), memory=(1024, 1024), timeout=600,
                  # This fixed, trusted process is the only stage that can
                  # receive a repository-scoped GitHub token. Keep its egress
                  # to the exact GitHub and PyPI hosts needed for source and
                  # hash-pinned wheel retrieval. Modal added domain allowlists
                  # in SDK 1.5.0; runtime selection requires SDK 1.6.4.
                  outbound_domain_allowlist=["github.com", "pypi.org", "files.pythonhosted.org"],
                  volumes={"/source-store": source_volume,
                           "/checkpoint-store": checkpoint_volume}, env=env)


def create_owner_runpod_source_sandbox(request, *, app, image, source_volume, checkpoint_volume,
                                      create, source_token=None):
    """Create the fixed source stage after a durable, budgeted owner claim."""
    import json
    from owner_runpod_source_contract import validate_request

    plan = validate_request(request)
    if image is None or source_token is not None and not valid_source_token(source_token):
        raise ValueError('invalid_runpod_source_sandbox')
    payload = json.dumps(request, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    if len(payload.encode('utf-8')) > 131072:
        raise ValueError('invalid_runpod_source_sandbox')
    run = plan['run_id']
    env = {'GPU_CONTROL_RUNPOD_SOURCE_REQUEST': payload}
    if source_token is not None:
        env['GPU_CONTROL_SOURCE_TOKEN'] = source_token
    return create('python', '/root/site-modal/owner_runpod_source_stage.py',
        app=app, image=image, name=f'owner-runpod-source-{run}', runtime='gvisor',
        tags={'gpu-control-run': run, 'gpu-control-operation': 'runpod_source',
              'gpu-control-plan': request['plan_fingerprint'], 'gpu-control-commit': plan['commit']},
        cpu=(1, 1), memory=(1024, 1024), timeout=600,
        outbound_domain_allowlist=['github.com', 'pypi.org', 'files.pythonhosted.org'],
        volumes={'/source-store': source_volume, '/checkpoint-store': checkpoint_volume}, env=env)


def create_owner_runpod_input_sandbox(request, *, app, image, source_volume, create, stage_secret=None):
    """Start fixed CPU preparation against a read-only, run-scoped source mount.

    The caller must own the durable dispatch claim, account for CPU spending,
    and reconcile termination. This helper does not submit a RunPod job.
    """
    import json
    from owner_hf_plan_binding import validate_owner_hf_plan_binding

    common = {'mode', 'owner', 'plan_fingerprint', 'saved_plan_json', 'plan', 'stage_binding'}
    if not isinstance(request, dict) or request.get('mode') not in ('describe', 'upload'):
        raise ValueError('invalid_runpod_input_sandbox')
    uploading = request['mode'] == 'upload'
    if (set(request) != common | ({'worker_plan', 'worker_fingerprint'} if uploading else set()) or
            (stage_secret is None) == uploading or image is None):
        raise ValueError('invalid_runpod_input_sandbox')
    plan = request['plan']
    validate_owner_hf_plan_binding(request['owner'], request['plan_fingerprint'], request['saved_plan_json'], plan)
    if plan.get('provider') != 'runpod_gpu' or plan.get('execution_kind') != 'owner_selected_python':
        raise ValueError('invalid_runpod_input_sandbox')
    if uploading:
        import hashlib
        from canonical_json import canonical_json_bytes
        worker = request['worker_plan']
        fingerprint = request['worker_fingerprint']
        if (not isinstance(worker, dict) or worker.get('run_id') != plan['run_id'] or
                not isinstance(fingerprint, str) or re.fullmatch(r'[a-f0-9]{64}', fingerprint) is None or
                hashlib.sha256(canonical_json_bytes(worker)).hexdigest() != fingerprint):
            raise ValueError('invalid_runpod_input_sandbox')
    payload = json.dumps(request, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    if len(payload.encode('utf-8')) > 196608:
        raise ValueError('invalid_runpod_input_sandbox')
    run = plan['run_id']
    network = {'outbound_domain_allowlist': ['gpu-control-sites.unjuno.chatgpt.site']} if uploading else {'block_network': True}
    return create('python', '/root/site-modal/owner_runpod_stage_entrypoint.py',
        app=app, image=image, name=f'owner-runpod-input-{request["mode"]}-{run}', runtime='gvisor',
        tags={'gpu-control-run': run, 'gpu-control-operation': f'runpod_input_{request["mode"]}',
              'gpu-control-plan': request['plan_fingerprint'],
              **({'gpu-control-worker': request['worker_fingerprint']} if uploading else {})},
        cpu=(1, 1), memory=(1024, 1024), timeout=600,
        volumes={'/source-store': source_volume.with_mount_options(sub_path=f'/{run}', read_only=True)},
        env={'GPU_CONTROL_RUNPOD_STAGE_REQUEST': payload},
        **({'secrets': [stage_secret]} if uploading else {}), **network)


def create_owner_kaggle_stage_sandbox(plan, *, account, accelerator, app, image,
                                      source_volume, checkpoint_volume, create, source_token=None):
    """Create only the fixed CPU source stage; no provider or GPU secrets enter it."""
    from owner_kaggle_stage_contract import validate_stage_inputs
    validate_stage_inputs(plan, account, accelerator, source_token)
    env = {'GPU_CONTROL_REPOSITORY': plan['repository'], 'GPU_CONTROL_COMMIT': plan['commit'],
           'GPU_CONTROL_RUN_ID': plan['run_id'], 'GPU_CONTROL_MANIFEST_SHA256': plan['manifest_sha256'],
           'GPU_CONTROL_LOCK_SHA256': plan['lock_sha256'], 'GPU_CONTROL_DEPENDENCIES_LOCK': plan['dependencies_lock'],
           'GPU_CONTROL_ENTRYPOINT': plan['command'][1], 'GPU_CONTROL_RUNTIME_SECONDS': str(plan['runtime_seconds']),
           'GPU_CONTROL_KAGGLE_ACCOUNT': account, 'GPU_CONTROL_KAGGLE_ACCELERATOR': accelerator,
           'GPU_CONTROL_TASK': plan.get('manifest', {}).get('task', 'train')}
    if 'dataset_source_wheel_bytes_limit' in plan:
        env['GPU_CONTROL_DATASET_MAX_BYTES'] = str(plan['dataset_source_wheel_bytes_limit'])
    if len(plan['command']) > 2:
        import json
        env['GPU_CONTROL_ARGUMENTS'] = json.dumps(plan['command'][2:], ensure_ascii=False, separators=(',', ':'))
    if 'kaggle_runtime_package_names' in plan:
        import json
        env['GPU_CONTROL_KAGGLE_RUNTIME_SELECTION'] = json.dumps({
            'names':plan['kaggle_runtime_package_names'], 'packages':plan['kaggle_runtime_packages']},
            sort_keys=True, separators=(',', ':'))
    if 'experiment_overlay' in plan:
        import json
        env['GPU_CONTROL_EXPERIMENT_OVERLAY'] = json.dumps(plan['experiment_overlay'], ensure_ascii=False,
            sort_keys=True, separators=(',', ':'))
    if source_token is not None:
        env['GPU_CONTROL_SOURCE_TOKEN'] = source_token
    return create('python', '/root/site-modal/owner_kaggle_stage_entrypoint.py',
                  app=app, image=image, name=f"owner-kaggle-stage-{plan['run_id']}",
                  tags={'gpu-control-run':plan['run_id'], 'gpu-control-operation':'kaggle_source_stage',
                        'gpu-control-commit':plan['commit']},
                  runtime='gvisor', cpu=(1, 1), memory=(1024, 1024), timeout=600,
                  outbound_domain_allowlist=['github.com', 'pypi.org', 'files.pythonhosted.org'],
                  volumes={'/source-store': source_volume, '/checkpoint-store': checkpoint_volume}, env=env)


def create_owner_kaggle_verify_sandbox(plan, ticket, *, app, image, create, kaggle_read_secret,
                                       ephemeral_admin=False):
    """Create one fixed read-only verifier after a durable one-shot grant.

    The caller authenticates the owner, consumes the exact D1-bound grant,
    validates image/secret identity and reconciles termination separately.
    This function itself is not a dispatch or cleanup proof.
    """
    if not isinstance(plan, dict) or not isinstance(ticket, dict):
        raise ValueError('invalid_kaggle_verification_sandbox')
    run, seconds, limit = plan.get('run_id'), plan.get('dataset_verification_runtime_seconds'), plan.get('dataset_source_wheel_bytes_limit')
    rate, total, budget = plan.get('staging_hourly_microusd'), plan.get('estimated_total_sandbox_cost_microusd'), plan.get('max_cost_microusd')
    upload_seconds = plan.get('dataset_upload_runtime_seconds')
    if (not isinstance(run, str) or re.fullmatch(r'[a-f0-9]{32}', run) is None or ticket.get('run_id') != run or
            plan.get('provider') != 'kaggle' or plan.get('execution_kind') != 'owner_selected_python' or
            plan.get('paid_fallback_allowed') is not False or type(plan.get('provider_max_cost_microusd')) is not int or
            plan['provider_max_cost_microusd'] != 0 or type(seconds) is not int or not 30 <= seconds <= 600 or
            type(limit) is not int or not 1 <= limit <= 4 * 1024**3 + 64 * 1024**2 or
            type(rate) is not int or not 1 <= rate <= 1_000_000_000 or type(total) is not int or
            type(upload_seconds) is not int or upload_seconds not in (60, 300) or
            total != (rate * (660 + upload_seconds + seconds) + 3239) // 3240 or type(budget) is not int or
            not total <= budget <= 1_000_000 or type(plan.get('staging_max_cost_microusd')) is not int or
            plan['staging_max_cost_microusd'] != budget or
            plan.get('staging_runtime_seconds') != 600 or
            plan.get('kernel_push_runtime_seconds') != 60 or not isinstance(plan.get('kaggle_owner'),str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,49}',plan['kaggle_owner']) is None or
            ticket.get('dataset_id') != f"{plan.get('kaggle_owner')}/gc-source-{run}" or
            type(ticket.get('dataset_version')) is not int or ticket['dataset_version'] != 1 or
            any(not isinstance(ticket.get(key), str) or re.fullmatch(r'[a-f0-9]{64}', ticket[key]) is None
                for key in ('source_sha256', 'wheelhouse_sha256', 'binding_sha256')) or
            kaggle_read_secret is None or image is None or type(ephemeral_admin) is not bool):
        raise ValueError('invalid_kaggle_verification_sandbox')
    return create('python', '/root/site-modal/owner_kaggle_verify_entrypoint.py',
        app=app, image=image, name=f'owner-kaggle-verify-{run}', runtime='gvisor',
        tags={'gpu-control-run':run, 'gpu-control-operation':'kaggle_dataset_verify',
              'gpu-control-binding':ticket['binding_sha256']},
        cpu=(1,1), memory=(1024,1024), timeout=seconds,
        outbound_domain_allowlist=['api.kaggle.com', 'www.kaggle.com', 'storage.googleapis.com'],
        secrets=[kaggle_read_secret], env={'GPU_CONTROL_RUN_ID':run,
            'GPU_CONTROL_KAGGLE_ACCOUNT':plan['kaggle_owner'],
            'GPU_CONTROL_SOURCE_SHA256':ticket['source_sha256'],
            'GPU_CONTROL_WHEELHOUSE_SHA256':ticket['wheelhouse_sha256'],
            'GPU_CONTROL_BINDING_SHA256':ticket['binding_sha256'],
            'GPU_CONTROL_VERIFY_RUNTIME_SECONDS':str(seconds), 'GPU_CONTROL_VERIFY_MAX_BYTES':str(limit),
            **({'GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN':'true'} if ephemeral_admin else {})})


def create_owner_kaggle_upload_sandbox(plan, ticket, *, app, image, source_volume, create, kaggle_secret,
                                       ephemeral_admin=False):
    """Allocate the fixed upload worker only after the caller consumes a grant.

    Caller must establish immutable image identity, D1 reservation/one-shot
    claim and a credential dedicated to this worker. No user code is executed.
    The worker is not live verified: keep admission closed.
    """
    limit = plan.get('dataset_source_wheel_bytes_limit', 64 * 1024**2) if isinstance(plan, dict) else None
    upload_seconds = plan.get('dataset_upload_runtime_seconds') if isinstance(plan, dict) else None
    if (type(limit) is not int or not 1 <= limit <= 4 * 1024**3 + 64 * 1024**2 or
            not isinstance(plan, dict) or not isinstance(ticket, dict) or
            not isinstance(plan.get('run_id'), str) or re.fullmatch(r'[a-f0-9]{32}', plan['run_id']) is None or
            ticket.get('run_id') != plan['run_id'] or plan.get('provider') != 'kaggle' or
            plan.get('execution_kind') != 'owner_selected_python' or
            type(upload_seconds) is not int or upload_seconds not in (60, 300) or
            upload_seconds == 300 and (type(plan.get('dataset_verification_runtime_seconds')) is not int or
                not 30 <= plan['dataset_verification_runtime_seconds'] <= 600) or
            plan.get('paid_fallback_allowed') is not False or type(plan.get('provider_max_cost_microusd')) is not int or
            plan['provider_max_cost_microusd'] != 0 or
            type(ephemeral_admin) is not bool or
            any(not isinstance(ticket.get(key), str) or re.fullmatch(r'[a-f0-9]{64}', ticket[key]) is None
                for key in ('source_sha256', 'wheelhouse_sha256', 'binding_sha256')) or kaggle_secret is None or image is None):
        raise ValueError('invalid_kaggle_upload_sandbox')
    run = plan['run_id']
    return create('python', '/root/site-modal/owner_kaggle_upload_entrypoint.py',
        app=app, image=image, name=f'owner-kaggle-upload-{run}', runtime='gvisor',
        tags={'gpu-control-run': run, 'gpu-control-operation': 'kaggle_dataset_create',
              'gpu-control-binding': ticket['binding_sha256']},
        cpu=(1, 1), memory=(1024, 1024), timeout=upload_seconds,
        outbound_domain_allowlist=['api.kaggle.com', 'storage.googleapis.com', 'www.googleapis.com'],
        volumes={'/dataset': source_volume.with_mount_options(sub_path=f'/{run}-kaggle/dataset', read_only=True)},
        secrets=[kaggle_secret], env={'GPU_CONTROL_RUN_ID': run,
            'GPU_CONTROL_KAGGLE_ACCOUNT': plan['kaggle_owner'],
            'GPU_CONTROL_DATASET_MAX_BYTES': str(limit),
            'GPU_CONTROL_UPLOAD_RUNTIME_SECONDS': str(upload_seconds),
            'GPU_CONTROL_SOURCE_SHA256': ticket['source_sha256'],
            'GPU_CONTROL_WHEELHOUSE_SHA256': ticket['wheelhouse_sha256'],
            **({'GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN': 'true'} if ephemeral_admin else {})})


def create_owner_kaggle_kernel_sandbox(plan, ticket, *, app, image, source_volume, create, kaggle_secret,
                                       ephemeral_admin=False):
    """Launch fixed kernel sender after its owner-bound one-shot grant is consumed."""
    if (not isinstance(plan, dict) or not isinstance(ticket, dict) or
            not isinstance(plan.get('run_id'), str) or re.fullmatch(r'[a-f0-9]{32}', plan['run_id']) is None or
            ticket.get('run_id') != plan['run_id'] or plan.get('provider') != 'kaggle' or
            plan.get('execution_kind') != 'owner_selected_python' or
            type(plan.get('kernel_push_runtime_seconds')) is not int or plan['kernel_push_runtime_seconds'] != 60 or
            plan.get('paid_fallback_allowed') is not False or type(plan.get('provider_max_cost_microusd')) is not int or
            plan['provider_max_cost_microusd'] != 0 or type(ticket.get('dataset_version')) is not int or
            ticket['dataset_version'] != 1 or not isinstance(ticket.get('runner_sha256'), str) or
            re.fullmatch(r'[a-f0-9]{64}', ticket['runner_sha256']) is None or
            not isinstance(ticket.get('binding_sha256'), str) or re.fullmatch(r'[a-f0-9]{64}', ticket['binding_sha256']) is None or
            image is None or kaggle_secret is None or type(ephemeral_admin) is not bool):
        raise ValueError('invalid_kaggle_kernel_sandbox')
    volume_id = source_volume.object_id
    if not isinstance(volume_id, str) or not re.fullmatch(r'vo-[a-zA-Z0-9]{8,128}', volume_id):
        raise ValueError('invalid_kaggle_kernel_volume')
    run = plan['run_id']
    return create('python', '/root/site-modal/owner_kaggle_kernel_entrypoint.py',
        app=app, image=image, name=f'owner-kaggle-kernel-{run}', runtime='gvisor',
        tags={'gpu-control-run': run, 'gpu-control-operation': 'kaggle_kernel_push',
              'gpu-control-binding': ticket['binding_sha256']},
        cpu=(1, 1), memory=(1024, 1024), timeout=60,
        outbound_domain_allowlist=['api.kaggle.com'],
        volumes={'/kernel': source_volume.with_mount_options(sub_path=f'/{run}-kaggle/kernel', read_only=True)},
        secrets=[kaggle_secret], env={'GPU_CONTROL_RUN_ID': run,
            'GPU_CONTROL_KAGGLE_ACCOUNT': plan['kaggle_owner'],
            'GPU_CONTROL_ACCELERATOR': plan['accelerator'],
            'GPU_CONTROL_RUNTIME_SECONDS': str(plan['runtime_seconds']),
            'GPU_CONTROL_RUNNER_SHA256': ticket['runner_sha256'],
            'GPU_CONTROL_KERNEL_VOLUME_ID': volume_id,
            'GPU_CONTROL_DATASET_VERSION': str(ticket['dataset_version']),
            **({'GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN': 'true'} if ephemeral_admin else {})})
