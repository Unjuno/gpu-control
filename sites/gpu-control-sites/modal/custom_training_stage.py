"""Stage a verified public Git object store in per-run private Volumes."""
import io
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path

from custom_training_fetch import fetch_public_commit
from custom_training_source import stage_commit
from custom_training_dependencies import download_locked_wheels, split_kaggle_runtime_lock, resolve_kaggle_runtime_packages


def remove_created_stage_tree(path, identity):
    """Remove a stage-owned directory after identity check; exclude concurrent writers."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != identity:
        raise ValueError('stage_cleanup_unconfirmed')
    # Only the fixed trusted stage writes these paths. Read-only source and
    # wheel directories must be made writable before removal.
    for root, _dirs, _files in os.walk(path, topdown=True, followlinks=False):
        os.chmod(root, 0o700)
    shutil.rmtree(path)


def stage_to_volumes(repository, commit, run_id, *, source_volume, checkpoint_volume,
                     source_token=None, fetch=fetch_public_commit,
                     download=download_locked_wheels):
    if not isinstance(run_id, str) or re.fullmatch(r"[a-f0-9]{32}", run_id) is None:
        raise ValueError("invalid_run_id")
    with tempfile.TemporaryDirectory(prefix="gpu-control-stage-") as temp:
        root = Path(temp)
        objects = root / "objects"
        if source_token is None:
            fetch(repository, commit, objects)
        else:
            fetch(repository, commit, objects, source_token=source_token)
        # Reject unsafe or oversized trees before uploading. The Sandbox later
        # repeats this validation and materializes the same commit itself.
        verification = root / "verification"
        staged = stage_commit(objects, commit, verification)
        manifest_path = verification / ".gpu-control" / "experiment.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise ValueError("training_manifest_missing")
        manifest_bytes = manifest_path.read_bytes()
        if len(manifest_bytes) > 8192:
            raise ValueError("training_manifest_invalid")
        try:
            manifest = json.loads(manifest_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("training_manifest_invalid") from exc
        entrypoint = manifest.get("entrypoint") if isinstance(manifest, dict) else None
        python_version = manifest.get("python_version") if isinstance(manifest, dict) else None
        lock_path = manifest.get("dependencies_lock") if isinstance(manifest, dict) else None
        if (not isinstance(entrypoint, str) or not entrypoint.endswith(".py") or entrypoint.startswith("/") or
                any(not part or part in (".", "..") or re.fullmatch(r"[A-Za-z0-9_.-]+", part) is None
                    for part in entrypoint.split("/")) or
                not isinstance(lock_path, str) or not lock_path.endswith(".lock") or lock_path.startswith("/") or
                any(not part or part in (".", "..") or re.fullmatch(r"[A-Za-z0-9_.-]+", part) is None
                    for part in lock_path.split("/"))):
            raise ValueError("training_manifest_invalid")
        lock_file = verification / lock_path
        script_file = verification / entrypoint
        if (lock_file.is_symlink() or script_file.is_symlink() or not lock_file.is_file() or not script_file.is_file() or
                not lock_file.resolve().is_relative_to(verification.resolve()) or
                not script_file.resolve().is_relative_to(verification.resolve())):
            raise ValueError("training_source_file_missing")
        wheelhouse = root / "wheelhouse"
        if python_version not in {"3.11", "3.12", "3.13"}:
            raise ValueError("training_manifest_invalid")
        wheels = download(lock_file, wheelhouse, python_version=python_version)
        _make_wheelhouse_readable(wheelhouse)
        source_binding = {"commit": staged["commit"],
                          "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                          "lock_sha256": hashlib.sha256(lock_file.read_bytes()).hexdigest(),
                          "dependencies_lock": lock_path, "entrypoint": entrypoint,
                          "wheelhouse_sha256": wheels["sha256"],
                          "wheelhouse_packages": wheels["packages"],
                          "wheelhouse_bytes": wheels["bytes"]}
        # No force overwrite: repeated staging under an occupied run ID fails.
        with source_volume.batch_upload() as upload:
            upload.put_directory(str(objects), f"/{run_id}")
        with source_volume.batch_upload() as upload:
            upload.put_directory(str(wheelhouse), f"/{run_id}/wheelhouse")
        # Ensure the per-run checkpoint subdirectory exists before mounting.
        with checkpoint_volume.batch_upload() as upload:
            upload.put_file(io.BytesIO(b""), f"/{run_id}/.gpu-control-run")
        source_volume.commit()
        checkpoint_volume.commit()
    return source_binding


def stage_to_mounts(repository, commit, run_id, *, source_root="/source-store",
                    checkpoint_root="/checkpoint-store", source_token=None,
                    fetch=fetch_public_commit, download=download_locked_wheels,
                    materialize=stage_commit, max_dataset_bytes=None, allow_kaggle_runtime_packages=False,
                    kaggle_runtime_selection=None, experiment_overlay=None):
    """Stage only through this fixed trusted CPU entrypoint inside a bounded Sandbox."""
    if not isinstance(run_id, str) or re.fullmatch(r"[a-f0-9]{32}", run_id) is None:
        raise ValueError("invalid_run_id")
    source_root, checkpoint_root = Path(source_root), Path(checkpoint_root)
    source_target, checkpoint_target = source_root / run_id, checkpoint_root / run_id
    if source_target.exists() or source_target.is_symlink() or checkpoint_target.exists() or checkpoint_target.is_symlink():
        raise ValueError("training_stage_already_exists")
    source_identity = checkpoint_identity = None
    source_created = checkpoint_created = False
    try:
        with tempfile.TemporaryDirectory(prefix="gpu-control-stage-") as temp:
            root = Path(temp)
            objects, verification = root / "objects", root / "verification"
            if source_token is None:
                fetch(repository, commit, objects)
            else:
                fetch(repository, commit, objects, source_token=source_token)
            staged = materialize(objects, commit, verification)
            if experiment_overlay is not None:
                from owner_source_bundle import apply_owner_experiment_overlay
                apply_owner_experiment_overlay(verification, experiment_overlay)
            manifest_path = verification / ".gpu-control" / "experiment.json"
            if manifest_path.is_symlink() or not manifest_path.is_file():
                raise ValueError("training_manifest_missing")
            manifest_bytes = manifest_path.read_bytes()
            if len(manifest_bytes) > 8192:
                raise ValueError("training_manifest_invalid")
            try:
                manifest = json.loads(manifest_bytes)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("training_manifest_invalid") from exc
            entrypoint = manifest.get("entrypoint") if isinstance(manifest, dict) else None
            python_version = manifest.get("python_version") if isinstance(manifest, dict) else None
            lock_path = manifest.get("dependencies_lock") if isinstance(manifest, dict) else None
            if (not isinstance(entrypoint, str) or not entrypoint.endswith(".py") or entrypoint.startswith("/") or
                    any(not part or part in (".", "..") or re.fullmatch(r"[A-Za-z0-9_.-]+", part) is None
                        for part in entrypoint.split("/")) or
                    not isinstance(lock_path, str) or not lock_path.endswith(".lock") or lock_path.startswith("/") or
                    any(not part or part in (".", "..") or re.fullmatch(r"[A-Za-z0-9_.-]+", part) is None
                        for part in lock_path.split("/"))):
                raise ValueError("training_manifest_invalid")
            lock_file, script_file = verification / lock_path, verification / entrypoint
            if (lock_file.is_symlink() or script_file.is_symlink() or not lock_file.is_file() or
                    not script_file.is_file() or not lock_file.resolve().is_relative_to(verification.resolve()) or
                    not script_file.resolve().is_relative_to(verification.resolve())):
                raise ValueError("training_source_file_missing")
            if python_version not in {"3.11", "3.12", "3.13"}:
                raise ValueError("training_manifest_invalid")
            runtime_packages = manifest.get('kaggle_runtime_packages')
            if runtime_packages is not None or kaggle_runtime_selection is not None:
                if allow_kaggle_runtime_packages is not True:
                    raise ValueError('training_manifest_invalid')
                runtime_packages = resolve_kaggle_runtime_packages(lock_file, runtime_packages, kaggle_runtime_selection)
                split_kaggle_runtime_lock(lock_file, runtime_packages)
            wheel_limit = None
            if max_dataset_bytes is not None:
                if type(max_dataset_bytes) is not int or max_dataset_bytes < 2:
                    raise ValueError("training_dataset_limit_invalid")
                # A wheelhouse larger than the entire Dataset limit cannot fit.
                # The assembly step checks the exact combined source + wheel
                # size; do not rebuild the source bundle merely to estimate it.
                wheel_limit = max_dataset_bytes
            # Stream verified wheels directly to the run-scoped source Volume;
            # avoid a second full wheelhouse on ephemeral disk.
            # Claim each target with an exclusive mkdir. A collision after the
            # preflight belongs to someone else and must never be removed.
            source_target.mkdir(mode=0o700, parents=False, exist_ok=False)
            source_created = True
            info = source_target.lstat()
            source_identity = (info.st_dev, info.st_ino)
            shutil.copytree(objects, source_target, dirs_exist_ok=True)
            wheelhouse = source_target / "wheelhouse"
            wheels = download(lock_file, wheelhouse, python_version=python_version,
                **({'max_total_bytes': wheel_limit} if wheel_limit is not None else {}),
                # A large Kaggle bundle may contain several GiB of pinned
                # wheels. Give it the existing downloader's bounded maximum;
                # the enclosing Sandbox still enforces the 600-second limit.
                **({'timeout': 300} if wheel_limit is not None and wheel_limit > 64 * 1024**2 else {}),
                **({'allow_empty': True, 'kaggle_runtime_packages': runtime_packages} if runtime_packages is not None else {}))
            _make_wheelhouse_readable(wheelhouse)
            binding = {"commit": staged["commit"],
                       "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                       "lock_sha256": hashlib.sha256(lock_file.read_bytes()).hexdigest(),
                       "dependencies_lock": lock_path, "entrypoint": entrypoint,
                       "wheelhouse_sha256": wheels["sha256"],
                       "wheelhouse_packages": wheels["packages"], "wheelhouse_bytes": wheels["bytes"]}
            marker = source_target / ".gpu-control-stage.json"
            marker.write_text(json.dumps(binding, sort_keys=True, separators=(",", ":")), encoding="utf-8")
            marker.chmod(0o600)
            checkpoint_target.mkdir(mode=0o711, parents=False)
            checkpoint_created = True
            info = checkpoint_target.lstat()
            checkpoint_identity = (info.st_dev, info.st_ino)
            checkpoint_target.chmod(0o711)
            (checkpoint_target / ".gpu-control-run").write_bytes(b"")
            # The sandbox mounts these run directories as roots. The workload
            # runs as uid 10001 and must traverse them without being able to
            # modify the trusted source or the checkpoint parent.
            source_target.chmod(0o555)
        return binding
    except Exception:
        cleanup_failed = (source_created and source_identity is None or
                          checkpoint_created and checkpoint_identity is None)
        for path, identity in ((source_target, source_identity), (checkpoint_target, checkpoint_identity)):
            if identity is not None:
                try:
                    remove_created_stage_tree(path, identity)
                except (OSError, ValueError):
                    cleanup_failed = True
        if cleanup_failed:
            raise ValueError('stage_cleanup_unconfirmed') from None
        raise


def _make_wheelhouse_readable(wheelhouse):
    """Allow the unprivileged workload UID to read only the staged wheels."""
    wheelhouse = Path(wheelhouse)
    if wheelhouse.is_symlink() or not wheelhouse.is_dir():
        raise ValueError("training_wheelhouse_invalid")
    for item in wheelhouse.iterdir():
        if item.is_symlink() or not item.is_file() or item.suffix != ".whl":
            raise ValueError("training_wheelhouse_invalid")
        item.chmod(0o444)
    wheelhouse.chmod(0o555)
