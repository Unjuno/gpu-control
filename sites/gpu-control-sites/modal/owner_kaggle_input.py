"""Read a run-bound source archive from a trusted Kaggle dataset mount.

The caller must bind the mount and expected digest to an authenticated plan.
This helper verifies content, not provider ownership, privacy, or isolation.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path

from owner_source_bundle import MAX_ARCHIVE_BYTES, extract_owner_source_bundle, check_deadline
from owner_source_runner import run_owner_source
from custom_training_dependencies import (MAX_PACKAGES, MAX_WHEELHOUSE_BYTES, validate_hashed_lock,
                                          NO_WHEELS, standalone_evaluation,
                                          split_kaggle_runtime_lock, resolve_kaggle_runtime_packages)
from custom_training_job import (artifacts_manifest, checkpoint_manifest,
                                 install_locked_dependencies, metrics_manifest)
from custom_training_plan import validate_custom_command, validate_output_paths
from owner_kaggle_metadata import (make_owner_dataset_metadata, OWNER_KAGGLE_SOURCE_BUNDLE,
                                   OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE)
from custom_training_process import kaggle_cuda_environment


def _normalize_declared_checkpoint(output_dir, outputs):
    """Expose one declared checkpoint under the existing readback filename.

    A manifest path checkpoint/name is relative to the provider's checkpoint
    directory. Never follow symlinks or guess between multiple saved files.
    The caller owns the output directory and must have stopped the workload.
    """
    if outputs is None:
        return
    validate_output_paths(outputs, require_checkpoint=False)
    root_fd = os.open(output_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            root_checkpoint = os.stat('checkpoint.pt', dir_fd=root_fd, follow_symlinks=False)
            if not stat.S_ISREG(root_checkpoint.st_mode):
                raise ValueError('invalid_checkpoint')
            root_present = True
        except FileNotFoundError:
            root_present = False
        matches = []
        standard_declared = any(len(value.split('/')) == 2 and value.split('/')[0].lower() in {'checkpoint', 'checkpoints'}
            and value.split('/')[1] == 'checkpoint.pt' for value in outputs)
        alternative_declared = False
        for declared in outputs:
            parts = declared.split('/')
            if len(parts) < 2 or parts[0].lower() not in {'checkpoint', 'checkpoints'}:
                continue
            if parts[1:] == ['checkpoint.pt']:
                continue  # The standard filename was checked above.
            alternative_declared = True
            parent = os.dup(root_fd)
            try:
                for part in parts[1:-1]:
                    next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                    os.close(parent)
                    parent = next_fd
                fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
                try:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= 1024**3:
                        raise ValueError('invalid_checkpoint')
                    matches.append((parts[1:], info.st_dev, info.st_ino))
                finally:
                    os.close(fd)
            except FileNotFoundError:
                continue
            finally:
                os.close(parent)
        if len(matches) > 1 or root_present and (matches or alternative_declared and not standard_declared):
            raise ValueError('ambiguous_checkpoint')
        if root_present:
            return
        if not matches:
            return
        parts, device, inode = matches[0]
        parent = os.dup(root_fd)
        try:
            for part in parts[:-1]:
                next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                os.close(parent)
                parent = next_fd
            os.link(parts[-1], 'checkpoint.pt', src_dir_fd=parent, dst_dir_fd=root_fd, follow_symlinks=False)
            linked = os.stat('checkpoint.pt', dir_fd=root_fd, follow_symlinks=False)
            if not stat.S_ISREG(linked.st_mode) or (linked.st_dev, linked.st_ino) != (device, inode):
                os.unlink('checkpoint.pt', dir_fd=root_fd)
                raise ValueError('checkpoint_changed')
        finally:
            os.close(parent)
    finally:
        os.close(root_fd)


def collect_owner_outputs(result, output_dir, artifact_paths, *, require_checkpoint=True, declared_outputs=None):
    """Collect bounded output evidence without interpreting workload files as code."""
    if type(require_checkpoint) is not bool:
        raise ValueError('invalid_evaluation_mode')
    checkpoint = metrics = None
    artifacts = []
    invalid = False
    try:
        _normalize_declared_checkpoint(output_dir, declared_outputs)
        checkpoint = checkpoint_manifest(output_dir)
    except (ValueError, OSError):
        invalid = True
    try:
        metrics = metrics_manifest(output_dir)
    except (ValueError, OSError):
        invalid = True
    try:
        artifacts = artifacts_manifest(output_dir, artifact_paths)
    except (ValueError, OSError):
        invalid = True
    if invalid:
        result = {**result, 'state': 'failed', 'failure_code': 'TRAINING_OUTPUT_INVALID'}
    elif result['state'] == 'succeeded' and metrics is None:
        result = {**result, 'state': 'failed', 'failure_code': 'TRAINING_METRICS_MISSING'}
    elif result['state'] == 'succeeded' and checkpoint is None and require_checkpoint:
        result = {**result, 'state': 'failed', 'failure_code': 'TRAINING_CHECKPOINT_MISSING'}
    elif result['state'] == 'timeout':
        result = {**result, 'state': 'failed', 'failure_code': 'TRAINING_RUNTIME_LIMIT'}
    if type(result.get('exit_code')) is int and result['exit_code'] < 0:
        # Signals are negative in Python but are not process exit codes. The
        # central ledger accepts null and preserves the bounded failure code.
        result = {**result, 'exit_code': None}
        if result['state'] == 'failed' and not result.get('failure_code'):
            result['failure_code'] = 'TRAINING_PROCESS_SIGNALED'
    return {**result, 'checkpoint': checkpoint, 'metrics': metrics, 'artifacts': artifacts}


def resolve_owner_dataset_mount(input_root, *, owner, run_id):
    """Find one known Kaggle mount layout; all mounted bytes are still hashed.

    Paths are derived from the bound owner and run, never from provider output.
    Refuse ambiguous or symlinked candidates rather than choose another input.
    """
    slug = make_owner_dataset_metadata(owner, run_id)['id'].split('/')[1]
    root = Path(input_root)
    if not root.is_dir():
        raise ValueError('dataset_mount_unavailable')
    matches = []
    for parts in ((slug,), (owner, slug), ('datasets', owner, slug)):
        candidate = root
        for part in parts:
            candidate = candidate / part
            try:
                mode = candidate.lstat().st_mode
            except FileNotFoundError:
                break
            if not stat.S_ISDIR(mode):
                raise ValueError('dataset_mount_invalid')
        else:
            matches.append(candidate)
    if not matches:
        raise ValueError('dataset_mount_unavailable')
    if len(matches) != 1:
        raise ValueError('dataset_mount_ambiguous')
    return matches[0]


def read_mounted_source_bundle(dataset_root, expected_sha256, *, deadline=None):
    check_deadline(deadline)
    if not isinstance(expected_sha256, str) or re.fullmatch(r'[a-f0-9]{64}', expected_sha256) is None:
        raise ValueError('invalid_source_digest')
    names = set(os.listdir(dataset_root)) & {OWNER_KAGGLE_SOURCE_BUNDLE, OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE}
    if len(names) != 1:
        raise ValueError('invalid_source_bundle')
    path = Path(dataset_root) / names.pop()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= MAX_ARCHIVE_BYTES:
            raise ValueError('invalid_source_bundle')
        chunks = bytearray()
        while True:
            check_deadline(deadline)
            chunk = stream.read(min(1024 * 1024, MAX_ARCHIVE_BYTES - len(chunks) + 1))
            if not chunk:
                break
            chunks.extend(chunk)
            if len(chunks) > MAX_ARCHIVE_BYTES:
                raise ValueError('invalid_source_bundle')
        data = bytes(chunks)
        if len(data) != info.st_size:
            raise ValueError('invalid_source_bundle')
    check_deadline(deadline)
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError('source_bundle_digest_mismatch')
    return data


def copy_mounted_wheelhouse(dataset_root, expected_sha256, destination, *, deadline=None, max_total_bytes=None):
    check_deadline(deadline)
    if max_total_bytes is None:
        max_total_bytes = MAX_WHEELHOUSE_BYTES
    if type(max_total_bytes) is not int or not 0 <= max_total_bytes <= MAX_WHEELHOUSE_BYTES:
        raise ValueError('invalid_wheelhouse_limit')
    if not isinstance(expected_sha256, str) or re.fullmatch(r'[a-f0-9]{64}', expected_sha256) is None:
        raise ValueError('invalid_wheelhouse_digest')
    target = Path(destination)
    # dataset_root is a trusted provider mount; pin it before file lookups.
    root_fd = os.open(dataset_root, os.O_RDONLY | os.O_DIRECTORY)
    created = completed = False
    try:
        names = sorted(os.listdir(root_fd))
        sources = set(names) & {OWNER_KAGGLE_SOURCE_BUNDLE, OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE}
        if len(sources) > 1:
            raise ValueError('invalid_wheelhouse')
        wheels = [name for name in names if name not in {
            OWNER_KAGGLE_SOURCE_BUNDLE, OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE, 'dataset-metadata.json'}]
        if not 0 <= len(wheels) <= MAX_PACKAGES:
            raise ValueError('invalid_wheelhouse')
        target.mkdir(mode=0o700, parents=False, exist_ok=False)
        created = True
        hashes, total = [], 0
        for name in wheels:
            check_deadline(deadline)
            if re.fullmatch(r'[A-Za-z0-9_.+-]{1,251}\.whl', name) is None:
                raise ValueError('invalid_wheelhouse')
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
            with os.fdopen(fd, 'rb') as source:
                info = os.fstat(source.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size < 1:
                    raise ValueError('invalid_wheelhouse')
                digest, size = hashlib.sha256(), 0
                with (target / name).open('xb') as output:
                    while True:
                        check_deadline(deadline)
                        chunk = source.read(1024 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        total += len(chunk)
                        if size > info.st_size or total > max_total_bytes:
                            raise ValueError('wheelhouse_too_large')
                        digest.update(chunk)
                        output.write(chunk)
                if size != info.st_size:
                    raise ValueError('wheelhouse_changed')
                hashes.append(digest.hexdigest())
        actual = hashlib.sha256('\n'.join(sorted(hashes)).encode('ascii')).hexdigest()
        if actual != expected_sha256:
            raise ValueError('wheelhouse_digest_mismatch')
        check_deadline(deadline)
        completed = True
    finally:
        os.close(root_fd)
        if created and not completed:
            shutil.rmtree(target)


def run_mounted_owner_source(dataset_root, expected_sha256, entrypoint, *, manifest_sha256,
                             lock_sha256, wheelhouse_sha256, work_root, checkpoint_dir, runtime_seconds,
                             allow_evaluation_without_checkpoint=False, input_checkpoint=None, kaggle_runtime_selection=None,
                             preserve_kaggle_gpu_environment=False):
    """Run in a separately isolated worker, after verifying mounted bytes.

    This function alone does not establish provider identity, free quota,
    runtime isolation, GPU use, or provider cleanup. Expected hashes and the
    selected entrypoint must come from the authenticated owner-bound plan.
    """
    if type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 3600:
        raise ValueError('invalid_runtime')
    if type(preserve_kaggle_gpu_environment) is not bool:
        raise ValueError('invalid_provider_gpu_environment')
    deadline = time.monotonic() + runtime_seconds
    validate_custom_command(['python', entrypoint])
    archive = read_mounted_source_bundle(dataset_root, expected_sha256, deadline=deadline)
    with tempfile.TemporaryDirectory(prefix='gpu-control-kaggle-', dir=work_root) as temporary:
        root = Path(temporary)
        source = root / 'source'
        extract_owner_source_bundle(archive, expected_sha256, source, deadline=deadline)
        manifest_file = source / '.gpu-control' / 'experiment.json'
        if (not manifest_file.is_file() or manifest_file.stat().st_size > 8192 or
                hashlib.sha256(manifest_file.read_bytes()).hexdigest() != manifest_sha256):
            raise ValueError('manifest_digest_mismatch')
        try:
            manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
        except (ValueError, UnicodeError) as exc:
            raise ValueError('invalid_manifest') from exc
        lock_path = manifest.get('dependencies_lock') if isinstance(manifest, dict) else None
        if (not isinstance(manifest, dict) or manifest.get('schema_version') != 1 or
                manifest.get('task') not in {'train', 'evaluate'} or manifest.get('entrypoint') != entrypoint or
                not isinstance(lock_path, str) or len(lock_path) > 240 or not lock_path.endswith('.lock') or
                any(re.fullmatch(r'[A-Za-z0-9_.-]+', part) is None or part in {'.', '..'}
                    for part in lock_path.split('/'))):
            raise ValueError('invalid_manifest')
        if manifest.get('python_version') != f'{sys.version_info.major}.{sys.version_info.minor}':
            raise ValueError('kaggle_python_version_mismatch')
        if type(allow_evaluation_without_checkpoint) is not bool or (allow_evaluation_without_checkpoint and manifest['task'] != 'evaluate'):
            raise ValueError('invalid_evaluation_mode')
        arguments = manifest.get('arguments', [])
        validate_custom_command(['python', entrypoint, *arguments] if isinstance(arguments,list) else None, allow_arguments=True)
        if input_checkpoint is not None and manifest['task'] != 'evaluate':
            raise ValueError('invalid_evaluation_mode')
        artifact_paths = validate_output_paths(manifest.get('outputs'),
            require_checkpoint=not allow_evaluation_without_checkpoint)
        lock = source.joinpath(*lock_path.split('/'))
        if (not lock.is_file() or lock.stat().st_size > 65536 or
                hashlib.sha256(lock.read_bytes()).hexdigest() != lock_sha256):
            raise ValueError('lock_digest_mismatch')
        runtime_packages = manifest.get('kaggle_runtime_packages')
        if runtime_packages is not None or kaggle_runtime_selection is not None:
            runtime_packages = resolve_kaggle_runtime_packages(lock, runtime_packages, kaggle_runtime_selection)
        standalone = (allow_evaluation_without_checkpoint and input_checkpoint is None and
                      runtime_packages is None and standalone_evaluation(manifest, 'kaggle') and
                      lock.read_bytes() == NO_WHEELS)
        validate_hashed_lock(lock, allow_empty=runtime_packages is not None or standalone)
        if runtime_packages:
            split_kaggle_runtime_lock(lock, runtime_packages)
        wheels = root / 'wheels'
        copy_mounted_wheelhouse(dataset_root, wheelhouse_sha256, wheels, deadline=deadline)
        remaining = int(deadline - time.monotonic())
        if remaining < 1:
            raise TimeoutError('owner_kaggle_runtime_expired')
        python = install_locked_dependencies(source, lock_path, wheels, root / 'runtime',
                                             drop_privileges=False, timeout_seconds=min(remaining, 300),
                                             **({'standalone': True} if standalone else {}),
                                             **({'kaggle_runtime_packages': runtime_packages} if runtime_packages is not None else {}))
        remaining = int(deadline - time.monotonic())
        if remaining < 1:
            raise TimeoutError('owner_kaggle_runtime_expired')
        result = run_owner_source(archive, expected_sha256, entrypoint, python,
                                  work_root=work_root, checkpoint_dir=checkpoint_dir,
                                  runtime_seconds=remaining, deadline=deadline, arguments=arguments,
                                  **({'provider_gpu_env':kaggle_cuda_environment(os.environ)} if preserve_kaggle_gpu_environment else {}),
                                  **({'pythonpath':manifest['pythonpath']} if 'pythonpath' in manifest else {}),
                                  **({'entrypoint_module':manifest['entrypoint_module']} if 'entrypoint_module' in manifest else {}),
                                  **({'input_checkpoint':input_checkpoint} if input_checkpoint is not None else {}))
        return collect_owner_outputs(result, checkpoint_dir, artifact_paths,
            require_checkpoint=not allow_evaluation_without_checkpoint, declared_outputs=manifest['outputs'])
