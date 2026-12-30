"""Unreleased one-job RunPod handler for a small, pinned source bundle.

The Sites adapter must authenticate the owner, stage an authorized Git commit,
validate its plan and budget, and bind the expected worker image before it may
send a request here. Execution is blocked unless a trusted durable result store
and atomic cross-worker claim are supplied. Do not enable this handler until
those integrations, provider reconciliation, isolation and billing boundaries
are verified.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import io
import json
import math
import os
import re
import stat
import subprocess
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from isolated_runner import run_isolated_cancellable
from owner_source_bundle import extract_owner_source_bundle
from claim_transport import OwnerClaimTransport
from artifact_transport import OwnerArtifactTransport
from input_transport import OwnerInputTransport, MAX_WHEELHOUSE_BYTES as _MAX_WHEELHOUSE_BYTES
from control_transport import OwnerControlTransport
from owner_bootstrap import GENERATED_LOCK, NO_WHEELS, validate_profile

_MAX_INPUT = 7 * 1024 * 1024
_MAX_WHEEL_BYTES = 1024**3
_MAX_ARTIFACT_BYTES = 1024**3
_MAX_TOTAL_ARTIFACT_BYTES = 2 * 1024**3
_HEX32 = re.compile(r"[a-f0-9]{32}\Z")
_HEX40 = re.compile(r"[a-f0-9]{40}\Z")
_HEX64 = re.compile(r"[a-f0-9]{64}\Z")
_PART = re.compile(r"[A-Za-z0-9_.-]+\Z")


_DEVICE_NAMES = {
    'T4': {'NVIDIA T4', 'Tesla T4'}, 'L4': {'NVIDIA L4'},
    'RTX 3090': {'NVIDIA GeForce RTX 3090'}, 'RTX A5000': {'NVIDIA RTX A5000'},
    'RTX A4000': {'NVIDIA RTX A4000'}, 'A40': {'NVIDIA A40'},
    'RTX A6000': {'NVIDIA RTX A6000'}, 'RTX 4090': {'NVIDIA GeForce RTX 4090'},
}
_SINGLE_DEVICE_PROFILES = tuple([name] for name in _DEVICE_NAMES if name not in ('T4', 'L4'))


def _assigned_gpu_matches(profile):
    """Check the allocated device before untrusted code runs; not proof of use."""
    if not isinstance(profile, str) or profile not in _DEVICE_NAMES:
        return False
    try:
        result = subprocess.run(
            ['/usr/bin/nvidia-smi', '--query-gpu=name', '--format=csv,noheader'],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}, timeout=5, check=True)
        if len(result.stdout) > 1024:
            return False
        names = result.stdout.decode('utf-8', 'strict').strip().splitlines()
        return len(names) == 1 and names[0].strip() in _DEVICE_NAMES[profile]
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return False


def _relative(value, suffix=None):
    return (isinstance(value, str) and 1 <= len(value) <= 240 and not value.startswith("/") and
            (suffix is None or value.endswith(suffix)) and
            all(part and part not in (".", "..") and _PART.fullmatch(part) for part in value.split("/")))


def _output_path(value):
    return (_relative(value) and (value == "metrics.json" or
            re.search(r"(^|/)(checkpoint|checkpoints)(/|$)", value, re.IGNORECASE) is not None or
            value.startswith("artifacts/") and len(value.split("/")) >= 2))


def _decode(value):
    if not isinstance(value, str) or len(value) > 4 * ((_MAX_INPUT + 2) // 3):
        raise ValueError("invalid_bundle")
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("invalid_bundle") from None


def _plan(value, fingerprint, expected_image, now):
    keys = {"schema_version", "run_id", "owner_binding_sha256", "repository", "commit", "source_sha256",
            "manifest_sha256", "dependencies_lock", "lock_sha256", "wheelhouse_sha256", "entrypoint",
            "arguments", "outputs", "gpu", "runtime_seconds", "max_cost_microusd", "image_digest", "expires_at"}
    if (not isinstance(value, dict) or set(value) != keys or type(value.get("schema_version")) is not int or
            value["schema_version"] != 1 or
            not isinstance(fingerprint, str) or not _HEX64.fullmatch(fingerprint) or
            not isinstance(expected_image, str) or re.fullmatch(r"sha256:[a-f0-9]{64}", expected_image) is None or
            value.get("image_digest") != expected_image or
            not isinstance(value.get("run_id"), str) or not _HEX32.fullmatch(value["run_id"]) or
            not isinstance(value.get("commit"), str) or not _HEX40.fullmatch(value["commit"]) or
            not isinstance(value.get("repository"), str) or
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", value["repository"]) is None or
            value["repository"].split("/")[1] in (".", "..") or
            any(not isinstance(value.get(key), str) or not _HEX64.fullmatch(value[key]) for key in
                ("owner_binding_sha256", "source_sha256", "manifest_sha256", "lock_sha256", "wheelhouse_sha256")) or
            not _relative(value.get("dependencies_lock"), ".lock") or not _relative(value.get("entrypoint"), ".py") or
            not isinstance(value.get("arguments"), list) or len(value["arguments"]) > 16 or
            any(not isinstance(arg, str) or not arg or len(arg.encode("utf-8")) > 256 or
                any(ord(char) < 32 or ord(char) == 127 for char in arg) for arg in value["arguments"]) or
            not isinstance(value.get("outputs"), list) or len(value["outputs"]) > 16 or
            any(not _output_path(path) for path in value["outputs"]) or len(set(value["outputs"])) != len(value["outputs"]) or
            "metrics.json" not in value["outputs"] or
            not isinstance(value.get("gpu"), str) or value["gpu"] not in _DEVICE_NAMES or
            type(value.get("runtime_seconds")) is not int or not 1 <= value["runtime_seconds"] <= 3000 or
            type(value.get("max_cost_microusd")) is not int or not 1 <= value["max_cost_microusd"] <= 1_000_000 or
            type(value.get("expires_at")) is not int or not now <= value["expires_at"] <= now + 3600):
        raise ValueError("invalid_plan")
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(canonical) > 16384 or hashlib.sha256(canonical).hexdigest() != fingerprint:
        raise ValueError("invalid_plan")
    return value


def _unpack_wheels(data, expected, destination, *, deadline=None, standalone=False):
    """Extract a verified wheelhouse without holding individual wheels in RAM.

    ``data`` may be an already bounded byte string or a trusted, seekable
    private file supplied by a future staged transport. The inline job payload
    remains limited by _MAX_INPUT; accepting a file here does not add a remote
    download endpoint or change admission.
    """
    destination.mkdir(mode=0o700)
    digests, total, seen = [], 0, set()
    if isinstance(data, bytes):
        if len(data) > _MAX_INPUT:
            raise ValueError("invalid_wheelhouse")
        source = io.BytesIO(data)
    elif hasattr(data, 'read') and hasattr(data, 'seek') and hasattr(data, 'tell'):
        data.seek(0, os.SEEK_END)
        if data.tell() > _MAX_WHEELHOUSE_BYTES + 1024 * 1024:
            raise ValueError("invalid_wheelhouse")
        data.seek(0)
        source = data
    else:
        raise ValueError("invalid_wheelhouse")
    if standalone:
        # Only the 22-byte empty archive produced by the trusted stager.
        if (standalone is not True or expected != hashlib.sha256(b'').hexdigest() or
                source.read(23) != b'PK\x05\x06' + bytes(18)):
            raise ValueError("invalid_wheelhouse")
        return
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        if not 1 <= len(entries) <= 128:
            raise ValueError("invalid_wheelhouse")
        for item in entries:
            if deadline is not None and time.monotonic()>=deadline:
                raise TimeoutError('input_deadline_expired')
            mode = item.external_attr >> 16
            name = item.filename
            if (name in seen or re.fullmatch(r"[A-Za-z0-9_.+-]{1,251}\.whl", name) is None or
                    item.is_dir() or item.compress_type != zipfile.ZIP_STORED or item.flag_bits & ~0x800 or
                    stat.S_IFMT(mode) not in (0, stat.S_IFREG) or not 1 <= item.file_size <= _MAX_WHEEL_BYTES):
                raise ValueError("invalid_wheelhouse")
            seen.add(name)
            total += item.file_size
            if total > _MAX_WHEELHOUSE_BYTES:
                raise ValueError("invalid_wheelhouse")
            digest, count = hashlib.sha256(), 0
            with archive.open(item) as src, (destination / name).open('xb') as dst:
                while chunk := src.read(1024 * 1024):
                    if deadline is not None and time.monotonic()>=deadline:
                        raise TimeoutError('input_deadline_expired')
                    count += len(chunk)
                    if count > item.file_size:
                        raise ValueError("invalid_wheelhouse")
                    digest.update(chunk)
                    dst.write(chunk)
            if count != item.file_size:
                raise ValueError("invalid_wheelhouse")
            digests.append(digest.hexdigest())
    if hashlib.sha256("\n".join(sorted(digests)).encode("ascii")).hexdigest() != expected:
        raise ValueError("invalid_wheelhouse")


def _verify_manifest(source, plan):
    path = source / ".gpu-control" / "experiment.json"
    if path.is_symlink() or not path.is_file() or not 1 <= path.stat().st_size <= 8192:
        raise ValueError("invalid_manifest")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != plan["manifest_sha256"]:
        raise ValueError("invalid_manifest")
    manifest = json.loads(data)
    keys = {"dependencies_lock", "entrypoint", "gpu_profiles", "outputs", "python_version", "schema_version", "task"}
    if (not isinstance(manifest, dict) or not keys.issubset(manifest) or
            set(manifest) - keys - {'arguments','pythonpath','entrypoint_module'} or
            type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1 or
            manifest.get("task") not in {"train", "evaluate"} or
            manifest.get("python_version") != "3.12" or manifest.get("entrypoint") != plan["entrypoint"] or
            manifest.get("dependencies_lock") != plan["dependencies_lock"] or
            manifest.get("arguments", []) != plan["arguments"] or manifest.get("outputs") != plan["outputs"] or
            not isinstance(manifest.get("gpu_profiles"), list) or not 1 <= len(manifest["gpu_profiles"]) <= 2 or
            (manifest["gpu_profiles"] not in _SINGLE_DEVICE_PROFILES and
             any(profile not in ("T4", "L4") for profile in manifest["gpu_profiles"])) or
            len(set(manifest["gpu_profiles"])) != len(manifest["gpu_profiles"]) or
            plan["gpu"] not in manifest["gpu_profiles"]):
        raise ValueError("invalid_manifest")
    if manifest["task"] == "train" and not any(
            re.search(r"(^|/)(checkpoint|checkpoints)(/|$)", path, re.IGNORECASE) for path in plan["outputs"]):
        raise ValueError("invalid_manifest")
    lock = source.joinpath(*plan["dependencies_lock"].split("/"))
    script = source.joinpath(*plan["entrypoint"].split("/"))
    try:
        if (lock.resolve(strict=True) != lock or script.resolve(strict=True) != script or
                not stat.S_ISREG(lock.lstat().st_mode) or not stat.S_ISREG(script.lstat().st_mode) or
                not 1 <= lock.stat().st_size <= 65536 or hashlib.sha256(lock.read_bytes()).hexdigest() != plan["lock_sha256"]):
            raise ValueError("invalid_manifest")
    except OSError as exc:
        raise ValueError("invalid_manifest") from exc
    if plan["lock_sha256"] == hashlib.sha256(NO_WHEELS).hexdigest():
        if (set(manifest) != keys or manifest['task'] != 'evaluate' or
                manifest['dependencies_lock'] != GENERATED_LOCK or
                manifest['gpu_profiles'] not in (['T4', 'L4'], *_SINGLE_DEVICE_PROFILES) or
                manifest['outputs'] != ['metrics.json'] or plan['wheelhouse_sha256'] != hashlib.sha256(b'').hexdigest()):
            raise ValueError('invalid_manifest')
    profile = {key:manifest[key] for key in ('pythonpath','entrypoint_module') if key in manifest}
    validate_profile(plan['entrypoint'], profile)
    return profile


def _expand_outputs(root, paths):
    """Expand declared directories only after the workload process stops.

    Reject symlinks, unexpected names, overlapping declarations and excessive
    file counts rather than following a path outside the run's output tree.
    """
    names, visited_dirs = [], 0
    for declared in paths:
        path = root.joinpath(*declared.split('/'))
        try:
            info = path.lstat()
            if path.resolve(strict=True) != path:
                raise ValueError('invalid_output')
            if stat.S_ISREG(info.st_mode):
                expanded = [declared]
            elif stat.S_ISDIR(info.st_mode):
                expanded = []
                for directory, dirs, files in os.walk(path, topdown=True, followlinks=False):
                    visited_dirs += 1
                    if visited_dirs > 128:
                        raise ValueError('output_too_large')
                    dirs.sort(); files.sort()
                    for child in dirs:
                        full = Path(directory) / child
                        if not stat.S_ISDIR(full.lstat().st_mode) or not _relative(full.relative_to(root).as_posix()):
                            raise ValueError('invalid_output')
                    for child in files:
                        full = Path(directory) / child
                        relative = full.relative_to(root).as_posix()
                        if not stat.S_ISREG(full.lstat().st_mode) or not _output_path(relative):
                            raise ValueError('invalid_output')
                        expanded.append(relative)
                        if len(expanded) + len(names) > 16:
                            raise ValueError('output_too_large')
                if not expanded:
                    raise ValueError('invalid_output')
            else:
                raise ValueError('invalid_output')
            if any(name in names for name in expanded):
                raise ValueError('invalid_output')
            names.extend(expanded)
            if len(names) > 16:
                raise ValueError('output_too_large')
        except OSError as exc:
            raise ValueError('invalid_output') from exc
    return names


async def _store_outputs(root, paths, plan, store):
    """Stream checked regular files to the trusted owner-bound result store.

    The store must independently verify the full stream against the supplied
    digest and return a durable receipt. It is injected by trusted runtime code,
    never selected by a job payload. A partial upload is not success.
    """
    artifacts, total, metrics = [], 0, None
    for name in _expand_outputs(root, paths):
        path = root.joinpath(*name.split("/"))
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or path.resolve(strict=True) != path or info.st_size < 1:
                raise ValueError("invalid_output")
            total += info.st_size
            if info.st_size > _MAX_ARTIFACT_BYTES or total > _MAX_TOTAL_ARTIFACT_BYTES:
                raise ValueError("output_too_large")
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                opened = os.fstat(stream.fileno())
                if (not stat.S_ISREG(opened.st_mode) or opened.st_size != info.st_size or
                        (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino)):
                    raise ValueError("invalid_output")
                digest, count, metric_bytes = hashlib.sha256(), 0, bytearray()
                while chunk := stream.read(1024 * 1024):
                    count += len(chunk)
                    if count > info.st_size:
                        raise ValueError("invalid_output")
                    digest.update(chunk)
                    if name == "metrics.json":
                        metric_bytes.extend(chunk)
                        if len(metric_bytes) > 8192:
                            raise ValueError("invalid_metrics")
                if count != info.st_size:
                    raise ValueError("invalid_output")
                if name == "metrics.json":
                    metrics = json.loads(metric_bytes)
                    if (not isinstance(metrics, dict) or not 1 <= len(metrics) <= 64 or
                            any(not isinstance(key, str) or re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", key) is None or
                                not (type(value) in (int, float, bool) or isinstance(value, str) and len(value.encode("utf-8")) <= 256) or
                                type(value) is float and not math.isfinite(value) for key, value in metrics.items())):
                        raise ValueError("invalid_metrics")
                checksum = digest.hexdigest()
                artifact_id = hashlib.sha256(name.encode("utf-8")).hexdigest()
                stream.seek(0)
                receipt = await store(plan["run_id"], plan["owner_binding_sha256"], name, stream, info.st_size, checksum)
                if (not isinstance(receipt, dict) or set(receipt) != {"artifact_id", "size_bytes", "sha256", "durable"} or
                        receipt["artifact_id"] != artifact_id or type(receipt["size_bytes"]) is not int or
                        receipt["size_bytes"] != info.st_size or receipt["sha256"] != checksum or receipt["durable"] is not True):
                    raise ValueError("artifact_store_unconfirmed")
        except OSError as exc:
            raise ValueError("invalid_output") from exc
        artifacts.append({"artifact_id": artifact_id, "path": name, "size_bytes": info.st_size, "sha256": checksum})
    return artifacts, metrics


async def _execute_with_control(task_factory,control,run_id,owner_binding,*,deadline=None):
    """Fail closed on cancellation or an unavailable control channel.

    The caller still must reconcile provider job termination. Polling is not
    an atomic guarantee that a process never starts after a cancellation.
    """
    async def poll():
        limit=5 if deadline is None else min(5,deadline-time.monotonic())
        if limit<=0: return None
        try: return await asyncio.wait_for(control(run_id,owner_binding),timeout=limit)
        except asyncio.TimeoutError: return None
    state=await poll()
    if state is not False:
        return {'state':'cancelled' if state is True else 'cleanup_unknown','gpu_used':None}
    task=asyncio.create_task(task_factory())
    try:
        while True:
            timeout=2 if deadline is None else min(2,max(0,deadline-time.monotonic()))
            done,_=await asyncio.wait({task},timeout=timeout)
            if done: return task.result()
            state=await poll()
            # The workload may finish while the control request is in flight.
            # Preserve its result instead of misreporting it as cancelled.
            if task.done(): return task.result()
            if state is not False:
                task.cancel()
                try: await task
                except asyncio.CancelledError: pass
                return {'state':'cancelled' if state is True else 'cleanup_unknown','gpu_used':None}
    except BaseException:
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass
        raise


class OwnerWorker:
    def __init__(self, *, execution_claim=None, artifact_store=None, input_transport=None, control_transport=None):
        self._lock, self._claimed = threading.Lock(), False
        # The production adapter must supply an authenticated, durable atomic
        # claim keyed by run ID and bound to owner/fingerprint across workers.
        # Per-process state alone cannot prevent RunPod from retrying a job on
        # a fresh worker; a different fingerprint must not re-use the run ID.
        self._execution_claim = execution_claim
        self._artifact_store = artifact_store
        self._input_transport = input_transport
        self._control_transport = control_transport

    async def handler(self, job):
        with self._lock:
            if self._claimed:
                return {"state": "rejected", "reason": "WORKER_ALREADY_USED"}
            self._claimed = True
        phase = 'request'
        callback_claim = callback_store = callback_input = callback_control = None
        try:
            body = job.get("input") if isinstance(job, dict) else None
            required = {"plan", "plan_fingerprint", "source_base64", "wheelhouse_base64"}
            staged_required = {"plan", "plan_fingerprint", "staged_inputs"}
            if not isinstance(body, dict) or set(body) not in (required, required | {"callback_key_b64"},
                    staged_required, staged_required | {"callback_key_b64"}) or (
                    'staged_inputs' in body and body['staged_inputs'] is not True):
                raise ValueError("invalid_input")
            plan = _plan(body["plan"], body["plan_fingerprint"], os.environ.get("GPU_CONTROL_IMAGE_DIGEST", ""), int(time.time()))
            deadline=time.monotonic()+plan['runtime_seconds']
            execution_claim, artifact_store, input_transport = self._execution_claim, self._artifact_store, self._input_transport
            control_transport=self._control_transport
            if 'callback_key_b64' in body:
                # A run-specific key is only accepted from the trusted queue
                # payload when the immutable worker configuration opts in.
                # Remove it before source code or result handling can see it.
                key_text = body.pop('callback_key_b64')
                if (os.environ.get('GPU_CONTROL_OWNER_CALLBACKS_ENABLED') != 'true' or
                        execution_claim is not None or artifact_store is not None or input_transport is not None or control_transport is not None or
                        not isinstance(key_text, str) or re.fullmatch(r'[A-Za-z0-9+/]{43}=', key_text) is None):
                    raise ValueError('invalid_callback_credential')
                try:
                    key = bytearray(base64.b64decode(key_text, validate=True))
                    if len(key) != 32 or base64.b64encode(key).decode('ascii') != key_text:
                        raise ValueError('invalid_callback_credential')
                    callback_claim = OwnerClaimTransport(bytes(key))
                    execution_claim = callback_claim
                    callback_store = OwnerArtifactTransport(body['plan_fingerprint'], bytes(key))
                    artifact_store = callback_store
                    callback_input = OwnerInputTransport(body['plan_fingerprint'], bytes(key))
                    input_transport = callback_input
                    callback_control = OwnerControlTransport(body['plan_fingerprint'],bytes(key))
                    control_transport = callback_control
                finally:
                    if 'key' in locals():
                        key[:] = bytes(len(key))
                    key_text = None
            if not callable(execution_claim):
                return {"state": "blocked", "reason": "RUNPOD_EXECUTION_CLAIM_UNAVAILABLE"}
            if not callable(artifact_store):
                return {"state": "blocked", "reason": "RUNPOD_ARTIFACT_STORE_UNAVAILABLE"}
            with tempfile.TemporaryDirectory(prefix="gpu-control-runpod-") as directory:
                root = Path(directory).resolve(strict=True)
                source, wheels, output = root / "source", root / "wheelhouse", root / "output"
                if 'staged_inputs' in body:
                    if not callable(input_transport):
                        return {"state":"blocked", "reason":"RUNPOD_INPUT_TRANSPORT_UNAVAILABLE"}
                    # A provider retry must never consume these owner-bound
                    # inputs and start a second job. Claim once before fetch.
                    claimed = await execution_claim(plan["run_id"], body["plan_fingerprint"], plan["owner_binding_sha256"])
                    if claimed is not True:
                        return {"state":"blocked", "reason":"RUNPOD_EXECUTION_NOT_CLAIMED"}
                    phase = 'source_download'
                    with tempfile.TemporaryFile() as source_file, tempfile.TemporaryFile() as wheel_file:
                        if await input_transport(plan['run_id'],plan['owner_binding_sha256'],'source',source_file,deadline=deadline) is not True:
                            if time.monotonic()>=deadline: raise TimeoutError('input_deadline_expired')
                            raise ValueError('source_transport_failed')
                        phase = 'wheelhouse_download'
                        if await input_transport(plan['run_id'],plan['owner_binding_sha256'],'wheelhouse',wheel_file,deadline=deadline) is not True:
                            if time.monotonic()>=deadline: raise TimeoutError('input_deadline_expired')
                            raise ValueError('wheelhouse_transport_failed')
                        phase = 'source_extract'
                        source_file.seek(0)
                        extract_owner_source_bundle(source_file.read(68*1024*1024+1),plan['source_sha256'],source,deadline=deadline)
                        phase = 'manifest'
                        profile = _verify_manifest(source, plan)
                        phase = 'wheelhouse_extract'
                        _unpack_wheels(wheel_file, plan['wheelhouse_sha256'], wheels, deadline=deadline,
                                       standalone=plan['lock_sha256'] == hashlib.sha256(NO_WHEELS).hexdigest())
                else:
                    source_bytes, wheel_bytes = _decode(body["source_base64"]), _decode(body["wheelhouse_base64"])
                    if len(source_bytes) + len(wheel_bytes) > _MAX_INPUT:
                        raise ValueError("invalid_bundle")
                    extract_owner_source_bundle(source_bytes, plan["source_sha256"], source,deadline=deadline)
                    profile = _verify_manifest(source, plan)
                    _unpack_wheels(wheel_bytes, plan["wheelhouse_sha256"], wheels, deadline=deadline,
                                   standalone=plan['lock_sha256'] == hashlib.sha256(NO_WHEELS).hexdigest())
                phase = 'output_setup'
                output.mkdir(mode=0o700)
                # False, ambiguous or failed claim results never trigger a GPU
                # process; recovery must reconcile this same run identity.
                if 'staged_inputs' not in body:
                    claimed = await execution_claim(plan["run_id"], body["plan_fingerprint"], plan["owner_binding_sha256"])
                if claimed is not True:
                    return {"state": "blocked", "reason": "RUNPOD_EXECUTION_NOT_CLAIMED"}
                if not _assigned_gpu_matches(plan['gpu']):
                    return {'state':'failed','reason':'RUNPOD_GPU_IDENTITY_UNVERIFIED',
                            'gpu_used':None,'cleanup':'unknown'}
                remaining=int(deadline-time.monotonic())
                if remaining<1:
                    return {'state':'timeout','gpu_used':None,'cleanup':'unknown'}
                def start():
                    return run_isolated_cancellable(source, output, wheels, plan["entrypoint"], plan["arguments"],
                        plan["dependencies_lock"], plan["lock_sha256"], remaining,
                        **({'profile':profile} if profile else {}))
                # Injected test primitives can omit control; callback-backed
                # production workers always construct it from the run key.
                phase = 'isolated_execution'
                result = await _execute_with_control(start,control_transport,plan['run_id'],plan['owner_binding_sha256'],deadline=deadline) \
                    if callable(control_transport) else await start()
                if not isinstance(result, dict):
                    raise ValueError("invalid_runtime_result")
                if result.get("state") != "succeeded":
                    state = result.get("state")
                    if state == "failed" and type(result.get("exit_code")) is int and result["exit_code"] != 0:
                        # The process has exited and isolation cleanup succeeded.
                        # A transport-level COMPLETED response must still carry
                        # the exact terminal failure accepted by the Sites ledger.
                        phase = "isolated_process_exit"
                        if result.get("failure_phase") in ("tensor_stage", "tensor_cuda_init", "tensor_child_launch",
                                                           "tensor_protocol", "tensor_evidence", "tensor_metrics", "tensor_exit"):
                            phase = result["failure_phase"]
                        raise ValueError("isolated_process_failed")
                    return {"state": state if state in {"failed", "timeout", "cancelled", "cleanup_unknown"} else "failed",
                            "gpu_used": None, "cleanup": "unknown"}
                if (type(result.get("exit_code")) is not int or result["exit_code"] != 0 or result.get("gpu_used") is not None or
                        not isinstance(result.get("output"), str) or len(result["output"].encode("utf-8")) > 65536 or
                        type(result.get("output_truncated")) is not bool):
                    raise ValueError("invalid_runtime_result")
                observed = {}
                tensor = plan['entrypoint'].endswith('_tensor.py') and plan['lock_sha256'] == hashlib.sha256(NO_WHEELS).hexdigest()
                if tensor:
                    count = result.get("synchronized_cuda_matmuls")
                    if (type(count) is not int or not 1 <= count <= 2048 or result["output"] or
                            result["output_truncated"] or "worker_gpu_observation" in result):
                        raise ValueError("invalid_tensor_observation")
                    observed["synchronized_cuda_matmuls"] = count
                elif result.get("worker_gpu_observation") == "descendant_sm_sample":
                    observed["worker_gpu_observation"] = "descendant_sm_sample"
                phase = 'artifact_store'
                artifacts, metrics = await _store_outputs(output, plan["outputs"], plan, artifact_store)
                return {"state": "completed_gpu_unverified",
                    "run_id": plan["run_id"], "plan_fingerprint": body["plan_fingerprint"],
                    "exit_code": 0, "gpu_used": None, "cleanup": "unknown", "artifacts": artifacts, "metrics": metrics,
                    "output": result["output"], "output_truncated": result["output_truncated"],
                    **observed,
                    "artifact_transport": "owner_store"}
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return {"state":"timeout","gpu_used":None,"cleanup":"unknown"}
        except Exception:
            # Only host-controlled literals. Never print exception text or user output.
            print('owner_worker_failure_phase=' + phase, flush=True)
            return {"state": "failed", "reason": "OWNER_RUNPOD_EXECUTION_FAILED", "gpu_used": None, "cleanup": "unknown"}
        finally:
            if callback_claim is not None:
                callback_claim.close()
            if callback_store is not None:
                callback_store.close()
            if callback_input is not None:
                callback_input.close()
            if callback_control is not None:
                callback_control.close()


if __name__ == "__main__":
    import runpod
    runpod.serverless.start({"handler": OwnerWorker().handler, "refresh_worker": True})
