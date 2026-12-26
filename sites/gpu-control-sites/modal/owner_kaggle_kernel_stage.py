"""Prepare a private Kaggle script from reviewed worker modules and a bound plan.

This only prepares local files: callers must separately prove private dataset
ownership, establish a durable submission claim and enforce provider limits.
"""
import base64
import hashlib
import io
import json
import re
import shutil
import zipfile
from pathlib import Path

from custom_training_plan import validate_custom_command
from owner_kaggle_metadata import make_owner_kaggle_metadata

MODULES = (
    'custom_training_dependencies.py', 'custom_training_job.py',
    'custom_training_plan.py', 'custom_training_process.py', 'custom_training_source.py',
    'owner_kaggle_input.py', 'owner_kaggle_metadata.py', 'owner_source_bundle.py', 'owner_source_runner.py',
)


def stage_owner_kernel(destination, *, owner, run_id, accelerator, source_sha256,
                       manifest_sha256, lock_sha256, wheelhouse_sha256, entrypoint,
                       runtime_seconds, task='train', kaggle_runtime_selection=None):
    metadata = make_owner_kaggle_metadata(owner, run_id, accelerator)
    for digest in (source_sha256, manifest_sha256, lock_sha256, wheelhouse_sha256):
        if not isinstance(digest, str) or re.fullmatch(r'[a-f0-9]{64}', digest) is None:
            raise ValueError('invalid_plan_digest')
    validate_custom_command(['python', entrypoint])
    if type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 3600:
        raise ValueError('invalid_runtime')
    if task not in ('train', 'evaluate'):
        raise ValueError('invalid_task')
    if kaggle_runtime_selection is not None:
        from custom_training_dependencies import validate_kaggle_runtime_packages
        if (not isinstance(kaggle_runtime_selection, dict) or set(kaggle_runtime_selection) != {'names','packages'} or
                not isinstance(kaggle_runtime_selection['names'], list) or
                not 1 <= len(kaggle_runtime_selection['names']) <= 32 or
                any(not isinstance(name, str) for name in kaggle_runtime_selection['names']) or
                kaggle_runtime_selection['names'] != sorted(set(kaggle_runtime_selection['names']))):
            raise ValueError('invalid_kaggle_runtime_packages')
        packages = validate_kaggle_runtime_packages(kaggle_runtime_selection['packages'])
        if any(name not in packages for name in kaggle_runtime_selection['names']):
            raise ValueError('invalid_kaggle_runtime_packages')
    config = {'input_root': '/kaggle/input', 'owner': owner, 'run_id': run_id,
              'source_sha256': source_sha256, 'manifest_sha256': manifest_sha256,
              'lock_sha256': lock_sha256, 'wheelhouse_sha256': wheelhouse_sha256,
              'entrypoint': entrypoint, 'runtime_seconds': runtime_seconds, 'task': task}
    if kaggle_runtime_selection is not None:
        config['kaggle_runtime_selection'] = kaggle_runtime_selection
    bundle = io.BytesIO()
    root = Path(__file__).resolve().parent
    with zipfile.ZipFile(bundle, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in MODULES:
            path = root / name
            if not path.is_file() or path.is_symlink():
                raise ValueError('invalid_worker_module')
            data = path.read_bytes()
            if not 1 <= len(data) <= 1024 * 1024:
                raise ValueError('invalid_worker_module')
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    encoded = base64.b64encode(bundle.getvalue()).decode('ascii')
    # JSON-as-literal avoids interpolating plan-controlled strings into code.
    script = ('import base64, json, pathlib, subprocess, sys, tempfile, time\n'
              f'config = json.loads({json.dumps(json.dumps(config, sort_keys=True))})\n'
              f'worker = base64.b64decode({encoded!r}, validate=True)\n'
              'deadline = time.monotonic() + config["runtime_seconds"] - min(60, config["runtime_seconds"] // 3)\n'
              'with tempfile.TemporaryDirectory(prefix="gpu-control-worker-") as tmp:\n'
              '    bundle = pathlib.Path(tmp) / "worker.zip"\n'
              '    bundle.write_bytes(worker)\n'
              '    sys.path.insert(0, str(bundle))\n'
              '    from owner_kaggle_input import resolve_owner_dataset_mount, run_mounted_owner_source\n'
              '    output = pathlib.Path("/kaggle/working")\n'
              '    checkpoint = output / "checkpoint"\n'
              '    checkpoint.mkdir(mode=0o700, exist_ok=False)\n'
              '    try:\n'
              '        dataset = resolve_owner_dataset_mount(config["input_root"], owner=config["owner"], run_id=config["run_id"])\n'
              '        remaining = int(deadline - time.monotonic())\n'
              '        if remaining < 1:\n'
              '            raise TimeoutError("runtime_expired")\n'
              '        result = run_mounted_owner_source(dataset, config["source_sha256"],\n'
              '            config["entrypoint"], manifest_sha256=config["manifest_sha256"],\n'
              '            lock_sha256=config["lock_sha256"], wheelhouse_sha256=config["wheelhouse_sha256"],\n'
              '            work_root=tmp, checkpoint_dir=checkpoint, runtime_seconds=remaining,\n'
              '            allow_evaluation_without_checkpoint=config["task"] == "evaluate",\n'
              '            preserve_kaggle_gpu_environment=True,\n'
              '            kaggle_runtime_selection=config.get("kaggle_runtime_selection"))\n'
              '    except Exception as exc:\n'
              '        safe_codes = {"dataset_mount_unavailable":"KAGGLE_INPUT_MOUNT_UNAVAILABLE",\n'
              '                      "dataset_mount_invalid":"KAGGLE_INPUT_MOUNT_INVALID",\n'
              '                      "dataset_mount_ambiguous":"KAGGLE_INPUT_MOUNT_INVALID",\n'
              '                      "invalid_source_bundle":"KAGGLE_SOURCE_BUNDLE_INVALID",\n'
              '                      "source_bundle_digest_mismatch":"KAGGLE_SOURCE_DIGEST_MISMATCH",\n'
              '                      "manifest_digest_mismatch":"KAGGLE_MANIFEST_DIGEST_MISMATCH",\n'
              '                      "invalid_manifest":"KAGGLE_EXPERIMENT_MANIFEST_INVALID",\n'
              '                      "lock_digest_mismatch":"KAGGLE_LOCK_DIGEST_MISMATCH",\n'
              '                      "invalid_wheelhouse":"KAGGLE_WHEELHOUSE_INVALID",\n'
              '                      "wheelhouse_digest_mismatch":"KAGGLE_WHEELHOUSE_DIGEST_MISMATCH",\n'
              '                      "kaggle_python_version_mismatch":"KAGGLE_PYTHON_VERSION_MISMATCH",\n'
              '                      "kaggle_runtime_package_version_mismatch":"KAGGLE_RUNTIME_PACKAGE_VERSION_MISMATCH",\n'
              '                      "kaggle_runtime_lock_version_mismatch":"KAGGLE_RUNTIME_LOCK_MISMATCH"}\n'
              '        code = ("TRAINING_RUNTIME_LIMIT" if isinstance(exc, TimeoutError) else\n'
              '                safe_codes.get(str(exc), "TRAINING_SETUP_FAILED") if isinstance(exc, ValueError) else\n'
              '                "KAGGLE_DEPENDENCY_INSTALL_FAILED" if isinstance(exc, subprocess.CalledProcessError) else\n'
              '                "KAGGLE_RUNTIME_IO_FAILED" if isinstance(exc, OSError) else\n'
              '                "TRAINING_SETUP_FAILED")\n'
              '        result = {"state":"failed", "exit_code":None, "output":"", "output_truncated":False,\n'
              '                  "gpu_activity_seen":False, "checkpoint":None, "metrics":None, "artifacts":[],\n'
              '                  "failure_code":code}\n'
              '    result["gpu_usage_evidence"] = "process_sm_observed" if result["gpu_activity_seen"] else "unverified"\n'
              '    (output / "gpu-control-result.json").write_text(json.dumps(result), encoding="utf-8")\n'
              '    if result.get("state") != "succeeded":\n'
              '        raise RuntimeError("owner_workload_failed")\n')
    target, created, completed = Path(destination), False, False
    try:
        target.mkdir(mode=0o700, parents=False, exist_ok=False)
        created = True
        (target / 'runner.py').write_text(script, encoding='utf-8')
        (target / 'kernel-metadata.json').write_text(json.dumps(metadata, sort_keys=True) + '\n', encoding='utf-8')
        completed = True
        return {'kernel_id': metadata['id'], 'runner_sha256': hashlib.sha256(script.encode()).hexdigest()}
    finally:
        if created and not completed:
            shutil.rmtree(target)
