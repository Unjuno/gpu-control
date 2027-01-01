"""Authenticated Modal adapter for registered external and Modal GPU work.

This is infrastructure for the registered providers plus the fixed, reviewed
MAP-44M training lane. It has no API for arbitrary public provider operations,
commands, images, or credentials.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import modal
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from canonical_json import canonical_json_bytes
from custom_training_tool_args import uses_custom_training_lane
from owner_kaggle_adapter_readback import bounded_chunk_scratch, validate_kaggle_chunk_request, validate_kaggle_status_request, validate_kaggle_output_request, validate_kaggle_dataset_recovery_request
from owner_kaggle_readback_runner import readback_owner_kaggle
from owner_kaggle_token_cache import EphemeralControlTokenCache
from owner_kaggle_token_guard import KaggleTokenRateLimited
from provider_image_manifest import ignore_provider_image_path, provider_source_root


APP_NAME = "gpu-control-provider-adapter"
SOURCE_SHA = "44a1b806160ab5bc721a370d034a6dfcb28f27a8"
MAX_BODY_BYTES = 64 * 1024
# RunPod source recovery carries both the exact saved plan bytes and its
# parsed projection; the latter must be checked against the former. Keep the
# larger bound limited to the two signed training lifecycle endpoints.
MAX_TRAINING_BODY_BYTES = 160 * 1024
MAX_CLOCK_SKEW_SECONDS = 60
MAX_LIFETIME_SECONDS = 120
TOOLS = re.compile(r"^(?:experiment_(?:capabilities|prepare|submit|status|result|artifact|cancel|list)|runpod_queue_request|training_(?:submit|status|cancel|checkpoint|artifact))$")
OWNER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}$")
NONCE = re.compile(r"^[0-9a-f]{32}$")
RUNPOD_ENDPOINT_ID = "wwlos460xbfw5q"
# Kaggle introspection reports the personal username as a lowercase slug.
# Keep the historical spelling for the fixed registered workload's manifests;
# new owner-selected resources and credentials use the canonical slug.
KAGGLE_ACCOUNT = "unjunoorg"
LEGACY_KAGGLE_ACCOUNT = "UnjunoOrg"

MODAL_ROOT = provider_source_root(__file__)

app = modal.App(APP_NAME)
data_volume = modal.Volume.from_name("gpu-control-provider-adapter-data", create_if_missing=True)
custom_source_volume = modal.Volume.from_name("gpu-control-owner-training-source", create_if_missing=True)
custom_checkpoint_volume = modal.Volume.from_name("gpu-control-owner-training-checkpoints", create_if_missing=True)
nonce_store = modal.Dict.from_name("gpu-control-provider-adapter-nonces", create_if_missing=True)
submission_store = modal.Dict.from_name("gpu-control-provider-adapter-submissions", create_if_missing=True)
provider_secret = modal.Secret.from_name("gpu-control-worker")
adapter_auth_secret = modal.Secret.from_name("gpu-control-provider-adapter-auth")

adapter_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("git")
    .pip_install(
        "fastapi==0.162.2", "pydantic==2.13.4", "jsonschema==4.26.0",
        "cryptography==46.0.4", "kaggle==2.2.5", "six==1.17.0",
        "huggingface_hub==2.4.0", "gradio_client==2.7.2",
    )
    .run_commands(
        f"mkdir -p /opt/orbitune-cache && git clone --filter=blob:none https://github.com/Unjuno/orbitune.git /opt/orbitune-cache/{SOURCE_SHA}",
        f"git -C /opt/orbitune-cache/{SOURCE_SHA} checkout --detach {SOURCE_SHA}",
        f"test \"$(git -C /opt/orbitune-cache/{SOURCE_SHA} rev-parse HEAD)\" = {SOURCE_SHA}",
        f"test -z \"$(git -C /opt/orbitune-cache/{SOURCE_SHA} status --porcelain --untracked-files=all)\"",
    )
)
adapter_image = (
    adapter_image
    .add_local_dir(str(MODAL_ROOT), remote_path="/root/site-modal", copy=True,
                   ignore=ignore_provider_image_path)
    .env({"PYTHONPATH": "/root/provider-runtime:/root/site-modal",
          "GPU_CONTROL_BUILD_COMMIT": os.environ.get('GPU_CONTROL_BUILD_COMMIT','unbound')})
)

api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

SAFE_PROVIDER_FAILURE_CODES = {
    "Kaggle worker token is not configured": "kaggle_token_not_configured",
    "Kaggle quota failed": "kaggle_quota_unavailable",
    "Kaggle quota returned invalid JSON": "kaggle_quota_invalid",
    "Kaggle quota returned an invalid object": "kaggle_quota_invalid",
    "Kaggle GPU quota is unknown or insufficient": "kaggle_quota_insufficient",
    "Kaggle latest snapshot failed": "kaggle_latest_snapshot_failed",
    "Kaggle latest snapshot returned invalid JSON": "kaggle_latest_snapshot_invalid",
    "Kaggle latest snapshot returned an invalid object": "kaggle_latest_snapshot_invalid",
    "Kaggle submission outcome unknown": "kaggle_submission_unknown",
}


def _error(code: str, status: int) -> JSONResponse:
    return JSONResponse({"code": code}, status_code=status)


def _auth_key() -> tuple[str, bytes]:
    key_id = os.environ.get("PROVIDER_ADAPTER_KEY_ID", "")
    encoded = os.environ.get("PROVIDER_ADAPTER_HMAC_KEY_B64", "")
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", key_id) is None:
        raise RuntimeError("adapter auth is not configured")
    try:
        key = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise RuntimeError("adapter auth is not configured") from exc
    if not 32 <= len(key) <= 4096:
        raise RuntimeError("adapter auth is not configured")
    return key_id, key


def _verify(raw: bytes, signature: str | None, expected_tool: str) -> tuple[str, str, dict[str, Any]]:
    limit = MAX_TRAINING_BODY_BYTES if expected_tool in {'training_submit','training_status'} else MAX_BODY_BYTES
    if not raw or len(raw) > limit or not isinstance(signature, str) or re.fullmatch(r"[0-9a-f]{64}", signature) is None:
        raise ValueError("invalid_delegation")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid_delegation") from exc
    if not isinstance(payload, dict) or canonical_json_bytes(payload) != raw or set(payload) != {
        "version", "key_id", "owner", "tool", "arguments", "nonce", "issued_at", "expires_at"
    }:
        raise ValueError("invalid_delegation")
    key_id, key = _auth_key()
    if payload["version"] != 1 or payload["key_id"] != key_id or not hmac.compare_digest(
            hmac.new(key, raw, hashlib.sha256).hexdigest(), signature):
        raise PermissionError("invalid_delegation")
    owner, tool, arguments = payload["owner"], payload["tool"], payload["arguments"]
    nonce, issued, expires = payload["nonce"], payload["issued_at"], payload["expires_at"]
    now = int(time.time())
    if (not isinstance(owner, str) or OWNER.fullmatch(owner) is None or
            not isinstance(tool, str) or TOOLS.fullmatch(tool) is None or tool != expected_tool or
            not isinstance(arguments, dict) or not isinstance(nonce, str) or NONCE.fullmatch(nonce) is None or
            type(issued) is not int or type(expires) is not int or issued > now + MAX_CLOCK_SKEW_SECONDS or
            expires < now or expires <= issued or expires - issued > MAX_LIFETIME_SECONDS or
            issued < now - MAX_LIFETIME_SECONDS - MAX_CLOCK_SKEW_SECONDS):
        raise ValueError("invalid_delegation")
    if not nonce_store.put(nonce, expires, skip_if_exists=True):
        raise FileExistsError("delegation_replayed")
    return owner, tool, arguments


def _service():
    if "/root/provider-runtime" not in sys.path:
        sys.path.insert(0, "/root/provider-runtime")
    if "/root/site-modal" not in sys.path:
        sys.path.insert(0, "/root/site-modal")
    from modal_gpu_backend import ModalGpuBackend
    from provider_adapter_core import ProviderAdapter
    from provider_runtime.huggingface_artifacts import HuggingFaceArtifactStore
    from provider_runtime.huggingface_space_backend import HuggingFaceSpaceBackend
    from provider_runtime.kaggle_backend import KaggleBackend
    from provider_runtime.settings import ProviderSettings
    from workload_registry import WORKLOADS
    from custom_training_plan import (owner_training_admission_enabled,
                                      owner_training_profile_settings, owner_training_profile_status)

    kaggle_token = os.environ.get("KAGGLE_API_TOKEN", "")
    hf_write = os.environ.get("HF_ARTIFACT_WRITE_TOKEN", "")
    hf_read = os.environ.get("HF_SPACE_READ_TOKEN", "")
    hf_artifact_read = os.environ.get("HF_ARTIFACT_READ_TOKEN", "")
    settings = ProviderSettings(
        enable_kaggle=bool(kaggle_token), kaggle_api_token=kaggle_token,
        kaggle_username=LEGACY_KAGGLE_ACCOUNT, kaggle_staging_root="/data/kaggle-stage",
        kaggle_source_cache_root="/opt/orbitune-cache",
        enable_huggingface_space=bool(hf_read), hf_space_read_token=hf_read,
        hf_artifact_write_token=hf_write,
        hf_artifact_read_token=hf_artifact_read,
        hf_artifact_repositories=(WORKLOADS["huggingface_evaluation"]["artifact_repository"],),
        hf_space_allowlist=(WORKLOADS["huggingface_evaluation"]["adapter_manifest"]["provider_resource_id"],),
        max_output_bytes=65536,
    )
    settings.validate()
    # The existing shared adapter store also publishes Kaggle artifacts, so a
    # read credential alone must never make it appear write-capable.
    artifact_store = HuggingFaceArtifactStore(settings) if hf_write else None
    kaggle = KaggleBackend(settings, artifact_store=artifact_store) if kaggle_token else None
    huggingface = HuggingFaceSpaceBackend(settings) if hf_read else None
    owner_training_config = owner_training_profile_settings(os.environ)
    owner_training = owner_training_profile_status(owner_training_config,
        admission_enabled=owner_training_admission_enabled(os.environ))
    owner_training["legacy_cancel_gpu_fence_v1"] = True
    return ProviderAdapter(kaggle, huggingface,
                           ModalGpuBackend(submission_store=submission_store),
                           artifact_store=artifact_store, owner_training=owner_training)


def _custom_training_backend():
    """Build the owner-selected lane only from control-plane-pinned runtime config."""
    image_id = os.environ.get("OWNER_TRAINING_RUNTIME_IMAGE_ID", "")
    image = modal.Image.from_id(image_id) if re.fullmatch(r"im-[A-Za-z0-9]{8,128}", image_id) else None
    if not Path("/source-store").is_dir() or not Path("/checkpoint-store").is_dir():
        raise ValueError("custom_training_source_volume_unavailable")
    from custom_training_backend import CustomTrainingBackend
    from custom_training_stage import stage_to_volumes

    def stage(repository, commit, run_id, *, source_token=None):
        return stage_to_volumes(repository, commit, run_id,
            source_volume=custom_source_volume, checkpoint_volume=custom_checkpoint_volume,
            source_token=source_token)

    def cleanup_source(run_id):
        if re.fullmatch(r"[a-f0-9]{32}", run_id or "") is None:
            return False
        custom_source_volume.reload()
        root = Path("/source-store")
        target = root / run_id
        if target.is_symlink():
            return False
        if target.exists():
            if not target.is_dir() or not target.resolve().is_relative_to(root.resolve()):
                return False
            import shutil
            shutil.rmtree(target)
            custom_source_volume.commit()
        return True

    def cleanup_checkpoint(run_id):
        if re.fullmatch(r"[a-f0-9]{32}", run_id or "") is None:
            return False
        custom_checkpoint_volume.reload()
        root = Path("/checkpoint-store")
        target = root / run_id
        if target.is_symlink():
            return False
        if target.exists():
            if not target.is_dir() or not target.resolve().is_relative_to(root.resolve()):
                return False
            import shutil
            shutil.rmtree(target)
            custom_checkpoint_volume.commit()
        return True

    def lookup(name):
        try:
            return modal.Sandbox.from_name(APP_NAME, name, include_terminated=True)
        except modal.exception.NotFoundError:
            return None

    def create(*args, **kwargs):
        try:
            return modal.Sandbox.create(*args, **kwargs)
        except modal.exception.AlreadyExistsError:
            existing = lookup(kwargs.get("name", ""))
            if existing is None:
                raise
            return existing

    return CustomTrainingBackend(
        app=app, image=image, stage_image=adapter_image,
        source_volume=custom_source_volume, checkpoint_volume=custom_checkpoint_volume,
        create=create, lookup=lookup,
        stage=stage, cleanup_source=cleanup_source,
        cleanup_checkpoint=cleanup_checkpoint,
        reload_source=custom_source_volume.reload, reload_output=custom_checkpoint_volume.reload,
        checkpoint_root="/checkpoint-store",
    )


def _owner_kaggle_stage_backend():
    from owner_kaggle_stage_backend import OwnerKaggleStageBackend

    def lookup(name):
        try:
            return modal.Sandbox.from_name(APP_NAME, name, include_terminated=True)
        except modal.exception.NotFoundError:
            return None

    # The stage runs the identical, already-built image of this worker. The
    # runtime-provided ID is compared with the signed plan before creation.
    image_id = os.environ.get("MODAL_IMAGE_ID", "")
    image = modal.Image.from_id(image_id) if re.fullmatch(r"im-[A-Za-z0-9]{8,128}", image_id) else None
    return OwnerKaggleStageBackend(app=app, image=image,
        source_volume=custom_source_volume, checkpoint_volume=custom_checkpoint_volume,
        create=modal.Sandbox.create, lookup=lookup,
        reload_source=custom_source_volume.reload, reload_output=custom_checkpoint_volume.reload)


def _owner_runpod_input_backend():
    from owner_runpod_input_backend import OwnerRunpodInputBackend

    def lookup(name):
        try:
            return modal.Sandbox.from_name(APP_NAME, name, include_terminated=True)
        except modal.exception.NotFoundError:
            return None

    image_id = os.environ.get('MODAL_IMAGE_ID', '')
    image = modal.Image.from_id(image_id) if re.fullmatch(r'im-[A-Za-z0-9]{8,128}', image_id) else None
    return OwnerRunpodInputBackend(app=app, image=image, source_volume=custom_source_volume,
        checkpoint_volume=custom_checkpoint_volume, create=modal.Sandbox.create, lookup=lookup,
        reload_source=custom_source_volume.reload, reload_output=custom_checkpoint_volume.reload)


def _custom_holder_terminal(holder_id, *, lookup=None):
    """Release a lock only on a terminal result for its exact spawned call."""
    if not isinstance(holder_id, str) or re.fullmatch(r"fc-[A-Za-z0-9]{8,128}", holder_id) is None:
        return False
    try:
        result = (lookup or modal.FunctionCall.from_id)(holder_id).get(timeout=0)
        return (isinstance(result, dict) and result.get("kind") == "owner-training-worker-v1" and
                result.get("holder_id") == holder_id)
    except modal.exception.FunctionTimeoutError:
        # Modal emits this terminal result after the invocation timeout and
        # exhausted retries, rather than for a zero-time poll of a live call.
        return True
    except modal.exception.OutputExpiredError:
        # Pinned SDK 1.6.4 emits this only when the call has no unfinished
        # inputs and its result is no longer retained. It is evidence about
        # the worker call, not about any Sandbox create RPC or cleanup.
        return True
    except Exception:
        return False


def _reviewed_legacy_worker_failed_before_result(run_id, fingerprint):
    # Narrow compatibility for the one reviewed 2026-12-10 attempt. Its
    # Modal v42 deployment used commit cdfb08a and its retained worker result
    # is bound to this exact historical call. Not a general cleanup proof.
    if (run_id != "a99f535884854069b39b332e32290c0b" or
            fingerprint != "4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4"):
        return False
    call_id = "fc-01M9G0T8NHMMQHWFZS40F6WWBN"
    try:
        result = modal.FunctionCall.from_id(call_id).get(timeout=0)
        return (isinstance(result, dict) and result.get("kind") == "owner-training-worker-v1" and
                result.get("holder_id") == call_id and result.get("error") == "invalid_delegation")
    except Exception:
        return False


def _sign_cancelled_stage_attestation(proof):
    key_id, key = _auth_key()
    signature = hmac.new(key, b"gpu-control-cancelled-stage-v1\0" + canonical_json_bytes(proof),
                         hashlib.sha256).hexdigest()
    return {"key_id": key_id, "payload": proof, "signature": signature}


def _dispatch_custom_training(owner, tool, arguments, *, holder_id):
    from custom_training_lifecycle import dispatch
    from custom_training_plan import (owner_training_admission_enabled,
                                      owner_training_profile_settings, validate_custom_plan)

    run_id = arguments.get("run_id")
    record = submission_store.get(f"custom-training:{run_id}") if isinstance(run_id, str) else None
    plan = (arguments.get("plan") if tool == "training_submit" else
            record.get("plan") if isinstance(record, dict) else arguments.get("approved_plan"))
    if not isinstance(plan, dict):
        raise ValueError("custom_training_plan_missing")
    if plan.get('provider') == 'runpod_gpu':
        runpod_admitted = (os.environ.get('OWNER_RUNPOD_SOURCE_STAGE_ENABLED') == 'true' and
                           plan.get('release_bound') is True and
                           plan.get('price_source') == 'operator_configured_maximum')
        if 'runpod_upload_ticket' in arguments:
            from owner_runpod_upload_lifecycle import dispatch_owner_runpod_upload
            return dispatch_owner_runpod_upload(submission_store, _owner_runpod_input_backend(), owner, tool, arguments,
                admission_enabled=runpod_admitted,
                image_id=os.environ.get('MODAL_IMAGE_ID', ''), secret_factory=modal.Secret.from_dict)
        if 'runpod_describe_ticket' in arguments:
            from owner_runpod_describe_lifecycle import dispatch_owner_runpod_describe
            return dispatch_owner_runpod_describe(submission_store, _owner_runpod_input_backend(), owner, tool, arguments,
                admission_enabled=runpod_admitted,
                image_id=os.environ.get('MODAL_IMAGE_ID', ''))
        from owner_runpod_source_lifecycle import dispatch_owner_runpod_source
        return dispatch_owner_runpod_source(submission_store, _owner_runpod_input_backend(), owner, tool, arguments,
            admission_enabled=runpod_admitted,
            image_id=os.environ.get('MODAL_IMAGE_ID', ''))
    if plan.get("provider") == "kaggle":
        if tool == "training_submit":
            if (not _owner_kaggle_upload_worker_ready() or not _owner_kaggle_kernel_worker_ready() or
                    os.environ.get('OWNER_KAGGLE_OUTPUT_READ_ENABLED') != 'true' or
                    ('dataset_verification_runtime_seconds' in plan and not _owner_kaggle_verifier_worker_ready()) or
                    owner_kaggle_readback_worker is None):
                from owner_kaggle_stage_lifecycle import reject_owner_kaggle_stage_image
                return reject_owner_kaggle_stage_image(submission_store, owner, arguments, account=KAGGLE_ACCOUNT,
                                                      reason='OWNER_KAGGLE_PIPELINE_NOT_READY')
            image_id = os.environ.get("MODAL_IMAGE_ID", "")
            if (re.fullmatch(r"im-[A-Za-z0-9]{8,128}", image_id) is None or
                    plan.get("image_digest") != image_id):
                from owner_kaggle_stage_lifecycle import reject_owner_kaggle_stage_image
                return reject_owner_kaggle_stage_image(submission_store, owner, arguments, account=KAGGLE_ACCOUNT)
        from owner_kaggle_stage_lifecycle import dispatch_owner_kaggle_stage
        result = dispatch_owner_kaggle_stage(submission_store, _owner_kaggle_stage_backend(),
            owner, tool, arguments, account=KAGGLE_ACCOUNT,
            admission_enabled=os.environ.get("OWNER_KAGGLE_ADMISSION_ENABLED") == "true")
        if tool == 'training_status' and result.get('phase') == 'source_ready':
            # Do not advertise the next step until the separately isolated
            # uploader is available in this exact running adapter.
            result = {**result, 'dataset_upload_ready': _owner_kaggle_upload_worker_ready()}
        return result

    def validate(plan_owner, fingerprint, candidate):
        profile = owner_training_profile_settings(os.environ)
        if candidate.get("execution_kind") != "owner_selected_python":
            raise ValueError("custom_training_execution_kind_invalid")
        validate_custom_plan(candidate, image_id=profile["image_id"], python_version=profile["python_version"],
            hourly_microusd=profile["hourly_microusd"],
            quote_expires_at=profile["quote_expires_at"], gpu=candidate.get("gpu"),
            manifest=candidate.get("manifest"), lock_sha256=candidate.get("lock_sha256"),
            staging_hourly_microusd=profile["staging_hourly_microusd"],
            max_runtime_seconds=profile["max_runtime_seconds"],
            max_cost_ceiling_microusd=profile["max_cost_microusd"],
            monthly_microusd=profile["monthly_microusd"],
            control_plane_sha=profile["control_plane_sha"])

    from custom_training_tool_args import lifecycle_arguments
    custom_args = lifecycle_arguments(tool, arguments, plan=plan)
    admission = owner_training_admission_enabled(os.environ)
    return dispatch(submission_store, _custom_training_backend(), owner, tool.removeprefix("training_"),
                    custom_args, validate=validate, admission_enabled=admission,
                    holder_id=holder_id, holder_terminal=_custom_holder_terminal,
                    legacy_worker_proof=_reviewed_legacy_worker_failed_before_result)


def _seal_custom_worker(owner, tool, arguments):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key_id, key = _auth_key()
    derived = hmac.new(key, b"gpu-control-owner-training-worker-v1", hashlib.sha256).digest()
    payload = canonical_json_bytes({"owner": owner, "tool": tool, "arguments": arguments,
                                    "issued_at": int(time.time())})
    limit = MAX_TRAINING_BODY_BYTES if tool in {'training_submit','training_status'} else MAX_BODY_BYTES
    if len(payload) > limit:
        raise ValueError("invalid_worker_envelope")
    nonce = os.urandom(12)
    ciphertext = AESGCM(derived).encrypt(nonce, payload, key_id.encode())
    return {"key_id": key_id, "nonce": base64.b64encode(nonce).decode(),
            "ciphertext": base64.b64encode(ciphertext).decode()}


def _open_custom_worker(envelope):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        if not isinstance(envelope, dict) or set(envelope) != {"key_id", "nonce", "ciphertext"}:
            raise ValueError()
        key_id, key = _auth_key()
        if (envelope["key_id"] != key_id or not isinstance(envelope["ciphertext"], str) or
                len(envelope["ciphertext"]) > 4 * ((MAX_TRAINING_BODY_BYTES + 18) // 3)):
            raise ValueError()
        nonce = base64.b64decode(envelope["nonce"], validate=True)
        ciphertext = base64.b64decode(envelope["ciphertext"], validate=True)
        if len(nonce) != 12:
            raise ValueError()
        derived = hmac.new(key, b"gpu-control-owner-training-worker-v1", hashlib.sha256).digest()
        plaintext = AESGCM(derived).decrypt(nonce, ciphertext, key_id.encode())
        if len(plaintext) > MAX_TRAINING_BODY_BYTES:
            raise ValueError()
        value = json.loads(plaintext)
        now = int(time.time())
        if (not isinstance(value, dict) or set(value) != {"owner", "tool", "arguments", "issued_at"} or
                not isinstance(value["owner"], str) or OWNER.fullmatch(value["owner"]) is None or
                value["tool"] not in {"training_submit", "training_status", "training_cancel"} or
                value["tool"] == 'training_cancel' and len(plaintext) > MAX_BODY_BYTES or
                not isinstance(value["arguments"], dict) or type(value["issued_at"]) is not int or
                not now - MAX_LIFETIME_SECONDS <= value["issued_at"] <= now + MAX_CLOCK_SKEW_SECONDS):
            raise ValueError()
        return value["owner"], value["tool"], value["arguments"]
    except Exception as exc:
        raise ValueError("invalid_worker_envelope") from exc


def _stage_binding_aad(owner, arguments):
    return canonical_json_bytes({'owner': owner, 'run_id': arguments.get('run_id'),
                                 'fingerprint': arguments.get('plan_fingerprint')})


def _seal_stage_binding(owner, arguments, binding, purpose=b'gpu-control-kaggle-stage-binding-v1'):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key_id, key = _auth_key()
    payload = canonical_json_bytes(binding)
    if len(payload) > 8192:
        raise ValueError('invalid_stage_binding')
    derived = hmac.new(key, purpose, hashlib.sha256).digest()
    nonce = os.urandom(12)
    ciphertext = AESGCM(derived).encrypt(nonce, payload, _stage_binding_aad(owner, arguments))
    return {'key_id': key_id, 'nonce': base64.b64encode(nonce).decode(),
            'ciphertext': base64.b64encode(ciphertext).decode()}


def _open_stage_binding(owner, arguments, envelope, purpose=b'gpu-control-kaggle-stage-binding-v1'):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        key_id, key = _auth_key()
        if (not isinstance(envelope, dict) or set(envelope) != {'key_id', 'nonce', 'ciphertext'} or
                envelope['key_id'] != key_id or not isinstance(envelope['ciphertext'], str) or
                len(envelope['ciphertext']) > 12000):
            raise ValueError()
        nonce = base64.b64decode(envelope['nonce'], validate=True)
        ciphertext = base64.b64decode(envelope['ciphertext'], validate=True)
        if len(nonce) != 12:
            raise ValueError()
        derived = hmac.new(key, purpose, hashlib.sha256).digest()
        result = json.loads(AESGCM(derived).decrypt(nonce, ciphertext, _stage_binding_aad(owner, arguments)))
        if not isinstance(result, dict):
            raise ValueError()
        return result
    except Exception as exc:
        raise ValueError('invalid_stage_binding') from exc


def _run_custom_training_worker(envelope_input):
    holder_id = modal.current_function_call_id()
    if not isinstance(holder_id, str) or re.fullmatch(r"fc-[A-Za-z0-9]{8,128}", holder_id) is None:
        raise RuntimeError("custom_training_holder_missing")
    envelope = {"kind": "owner-training-worker-v1", "holder_id": holder_id}
    try:
        owner, tool, arguments = _open_custom_worker(envelope_input)
        result = _dispatch_custom_training(owner, tool, arguments, holder_id=holder_id)
        stage_binding = result.pop('stage_binding', None)
        if stage_binding is not None:
            if tool != 'training_status' or result.get('phase') != 'source_ready':
                raise ValueError('invalid_stage_binding')
            result['sealed_stage_binding'] = _seal_stage_binding(owner, arguments, stage_binding)
        input_metadata = result.pop('input_metadata', None)
        if input_metadata is not None:
            if tool != 'training_status' or result.get('phase') not in ('inputs_described','inputs_uploaded'):
                raise ValueError('invalid_input_metadata')
            result['sealed_input_metadata'] = _seal_stage_binding(owner, arguments, input_metadata,
                purpose=b'gpu-control-runpod-input-metadata-v1')
        if 'dataset_upload_ready' in result and (tool != 'training_status' or
                result.get('phase') != 'source_ready' or stage_binding is None or
                type(result['dataset_upload_ready']) is not bool):
            raise ValueError('invalid_stage_readiness')
        stage_stop = result.get('stage_stop')
        if stage_stop is not None and (tool != 'training_status' or result.get('phase') not in ('source_ready','inputs_described','inputs_uploaded') or
                (stage_binding is None and input_metadata is None) or not isinstance(stage_stop, dict) or
                set(stage_stop) != {'sandbox_id','commit','exit_code'} or
                not isinstance(stage_stop['sandbox_id'], str) or
                re.fullmatch(r'sb-[A-Za-z0-9]{8,128}',stage_stop['sandbox_id']) is None or
                stage_stop['commit'] != (stage_binding if stage_binding is not None else input_metadata).get('commit') or
                type(stage_stop['exit_code']) is not int or stage_stop['exit_code'] != 0):
            raise ValueError('invalid_stage_stop')
        # FunctionCall results can be retained by Modal. Do not copy private
        # metrics, logs, checkpoints or artifact metadata into that store.
        return {**envelope, "result": {key: result[key] for key in
            ("state", "phase", "execution_state", "reason", "cancelled_stage_proof", "sealed_stage_binding", "sealed_input_metadata", "dataset_upload_ready", "stage_stop") if key in result}}
    except ValueError as exc:
        # Never print exception text or inputs: they may contain credentials.
        # Only fixed labels derived from an allowlisted source location are
        # emitted. A stack location does not prove that no RPC was sent.
        locations = {
            ("custom_training_sandbox.py", "create_training_stage_sandbox"): "stage_sandbox_call",
            ("_common.py", "_resolve_app_id_and_client"): "modal_app_resolution",
            ("custom_training_lifecycle.py", "_dispatch_locked"): "lifecycle_dispatch",
        }
        label = "other"
        trace = exc.__traceback__
        while trace is not None:
            code = trace.tb_frame.f_code
            label = locations.get((Path(code.co_filename).name, code.co_name), label)
            trace = trace.tb_next
        print(f"owner_training_invalid_input location={label}")
        return {**envelope, "error": "invalid_delegation"}
    except Exception as exc:
        print(f"Owner training worker failure: {type(exc).__module__}.{type(exc).__name__}")
        return {**envelope, "error": "provider_operation_failed"}


def _call_custom_training_worker(owner, tool, arguments):
    call = custom_training_worker.spawn(_seal_custom_worker(owner, tool, arguments))
    try:
        value = call.get(timeout=15)
    except TimeoutError:
        # The spawned call may still be operating. Never submit it again here;
        # subsequent requests reconcile through the durable run record.
        return {"state": "uncertain"}
    if (not isinstance(value, dict) or value.get("kind") != "owner-training-worker-v1" or
            value.get("holder_id") != call.object_id):
        raise RuntimeError("custom_training_worker_response_invalid")
    if value.get("error") == "invalid_delegation":
        raise ValueError("invalid_delegation")
    if value.get("error") is not None or not isinstance(value.get("result"), dict):
        raise RuntimeError("custom_training_worker_failed")
    result = value["result"]
    sealed_stage_binding = result.pop('sealed_stage_binding', None)
    if sealed_stage_binding is not None:
        if tool != 'training_status' or result.get('phase') != 'source_ready':
            raise ValueError('invalid_stage_binding')
        result['stage_binding'] = _open_stage_binding(owner, arguments, sealed_stage_binding)
    sealed_input_metadata = result.pop('sealed_input_metadata', None)
    if sealed_input_metadata is not None:
        if tool != 'training_status' or result.get('phase') not in ('inputs_described','inputs_uploaded'):
            raise ValueError('invalid_input_metadata')
        result['input_metadata'] = _open_stage_binding(owner, arguments, sealed_input_metadata,
            purpose=b'gpu-control-runpod-input-metadata-v1')
    if result.get("state") in {"succeeded", "failed", "cancelled"}:
        run_id = arguments.get("run_id")
        record = submission_store.get(f"custom-training:{run_id}") if isinstance(run_id, str) else None
        if (not isinstance(record, dict) or record.get("owner") != owner or
                record.get("fingerprint") != arguments.get("plan_fingerprint")):
            raise ValueError("run_identity_mismatch")
        terminal = record.get("terminal")
        if not isinstance(terminal, dict) or terminal.get("state") != result["state"]:
            return {"state": "uncertain"}
        return terminal
    return result


def _submission_binding(owner: str) -> str:
    return hashlib.sha256(owner.encode("utf-8")).hexdigest()


def _queued_handle(run: dict[str, Any]) -> dict[str, Any]:
    return {
        "provider": run["plan"]["provider"],
        "run_id": run["id"],
        "plan_fingerprint": run["fingerprint"],
        "transport": "modal_spawn_v1",
    }


def _queued_response(run: dict[str, Any]) -> dict[str, Any]:
    provider = run["plan"]["provider"]
    return {
        "schema_version": 2,
        "status": "pending",
        "human_summary": ("上限付きModal GPU実験を受け付けました。"
                          if provider == "modal_gpu"
                          else "登録済み無料providerへの投入を受け付けました。"),
        "machine_state": {
            "run_id": run["id"], "state": "queued",
            "provider": provider,
            "provider_handle": _queued_handle(run),
        },
        "next_allowed_actions": ["experiment_status", "experiment_cancel"],
        "blocking_reason": None,
    }


@app.function(
    image=adapter_image, secrets=[provider_secret, adapter_auth_secret],
    volumes={"/data": data_volume}, timeout=120, cpu=1, memory=1024,
    max_containers=1,
)
def provider_submit_worker(owner: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Run slow provider submission outside the bounded Sites HTTP request."""
    run_id = arguments.get("run_id", "")
    failure_stage = "service_initialization"
    try:
        service = _service()
        failure_stage = "submission_validation"
        run = service.validate_submission(owner, arguments)
        failure_stage = "claim_verification"
        record = submission_store.get(run_id)
        expected = {
            "owner_binding_sha256": _submission_binding(owner),
            "plan_fingerprint": run["fingerprint"],
        }
        if not isinstance(record, dict) or any(record.get(key) != value for key, value in expected.items()):
            raise RuntimeError("submission claim mismatch")
        submission_store.put(run_id, {**record, "state": "running",
                                     "worker_started_at": int(time.time())})
        failure_stage = "provider_submission"
        from provider_adapter_core import dispatch_input
        response = service.submit_validated(dispatch_input(run, arguments))
        failure_stage = "submission_persistence"
        submission_store.put(run_id, {**record, "state": "submitted", "response": response})
        data_volume.commit()
        return response
    except Exception as exc:
        from provider_adapter_core import AdapterError, provider_submission_failure_state
        code = exc.code if isinstance(exc, AdapterError) else SAFE_PROVIDER_FAILURE_CODES.get(
            str(exc), "provider_operation_failed")
        record = submission_store.get(run_id, {})
        state = provider_submission_failure_state(failure_stage, code)
        if failure_stage in {"provider_submission", "submission_persistence"}:
            # KaggleBackend writes its exact source/version reconciliation
            # journal to the mounted volume immediately before push. Commit
            # even on an exception so a later status request can recover the
            # same accepted version rather than treating it as absent.
            try:
                data_volume.commit()
            except Exception:
                pass
        # Keep diagnostics private and non-sensitive: never persist provider
        # stderr, exception text, credentials, paths, or request arguments.
        # The stable stage and Python exception class are sufficient to
        # distinguish adapter bugs from provider/quota failures.
        submission_store.put(run_id, {
            **record, "state": state, "error_code": code,
            "failure_stage": failure_stage,
            "exception_type": type(exc).__name__[:64],
            **({"uncertain_at": int(time.time())} if state == "uncertain" else {}),
        })
        return {"schema_version": 2, "status": "error", "code": code}


def _async_submit(owner: str, arguments: dict[str, Any]) -> dict[str, Any]:
    from provider_adapter_core import uncertain_submission_response

    service = _service()
    run = service.validate_submission(owner, arguments)
    run_id = run["id"]
    binding = _submission_binding(owner)
    claim = {
        "schema_version": 1, "state": "claimed", "run_id": run_id,
        "provider": run["plan"]["provider"],
        "plan_fingerprint": run["fingerprint"],
        "owner_binding_sha256": binding, "claimed_at": int(time.time()), "run": run,
    }
    inserted = submission_store.put(run_id, claim, skip_if_exists=True)
    record = claim if inserted else submission_store.get(run_id)
    if (not isinstance(record, dict) or record.get("owner_binding_sha256") != binding or
            record.get("plan_fingerprint") != run["fingerprint"] or
            record.get("provider") != run["plan"]["provider"]):
        from provider_adapter_core import AdapterError
        raise AdapterError("submission_identity_conflict", 409)
    if inserted:
        try:
            provider_submit_worker.spawn(owner, arguments)
        except Exception:
            submission_store.put(run_id, {**claim, "state": "uncertain",
                "failure_stage": "worker_spawn", "error_code": "provider_submit_worker_spawn_unknown",
                "uncertain_at": int(time.time())})
            return uncertain_submission_response(run_id, run["plan"]["provider"])
    if record.get("state") == "submitted" and isinstance(record.get("response"), dict):
        return record["response"]
    if record.get("state") == "failed":
        from provider_adapter_core import AdapterError
        raise AdapterError(str(record.get("error_code", "provider_operation_failed")), 503)
    if record.get("state") == "uncertain":
        return uncertain_submission_response(run_id, run["plan"]["provider"])
    return _queued_response(run)


def _async_observe(owner: str, tool: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
    from provider_adapter_core import provider_submission_failure_state, uncertain_submission_response

    handle = arguments.get("provider_handle")
    if not isinstance(handle, dict) or handle.get("transport") != "modal_spawn_v1":
        return None
    run_id = arguments.get("run_id")
    record = submission_store.get(run_id)
    if (not isinstance(record, dict) or record.get("owner_binding_sha256") != _submission_binding(owner) or
            record.get("plan_fingerprint") != handle.get("plan_fingerprint") or
            record.get("provider") != handle.get("provider")):
        from provider_adapter_core import AdapterError
        raise AdapterError("provider_handle_mismatch", 409)
    if (record.get("state") == "failed" and
            provider_submission_failure_state(record.get("failure_stage", ""),
                                              record.get("error_code", "")) == "uncertain"):
        # Upgrade legacy records written by the old broad exception handler:
        # a submission-stage failure never proves that the provider created
        # no resource, so do not expose its old false terminal/cleanup claim.
        record = {**record, "state": "uncertain", "uncertain_at": int(time.time())}
        submission_store.put(run_id, record)
    now = int(time.time())
    if (record.get("state") == "claimed" and
            isinstance(record.get("claimed_at"), int) and
            now - record["claimed_at"] > 125):
        # Modal may accept a spawn while the worker never gets far enough to
        # record its start (or fails during service initialization). A stale
        # claim is therefore ambiguous; surface it for reconciliation instead
        # of leaving it queued forever or submitting a replacement.
        record = {**record, "state": "uncertain", "failure_stage": "worker_spawn",
                  "error_code": "provider_submit_worker_start_unknown", "uncertain_at": now}
        submission_store.put(run_id, record)
    if (record.get("state") == "running" and
            isinstance(record.get("worker_started_at"), int) and
            now - record["worker_started_at"] > 125):
        # provider_submit_worker has a 120-second platform timeout. Its
        # disappearance is not evidence that the provider did not accept the
        # request, so reconcile it as uncertain instead of failed.
        record = {**record, "state": "uncertain", "failure_stage": "provider_submission",
                  "error_code": "provider_submit_worker_timeout", "uncertain_at": now}
        submission_store.put(run_id, record)
    if record.get("state") == "uncertain":
        run = record.get("run")
        if (isinstance(run, dict) and run.get("id") == run_id and
                run.get("fingerprint") == handle.get("plan_fingerprint") and
                run.get("plan", {}).get("provider") == record.get("provider") and
                record.get("owner_binding_sha256") == _submission_binding(owner)):
            try:
                recovered = _service().reconcile_submission(run)
            except Exception:
                recovered = None
            if isinstance(recovered, dict):
                record = {**record, "state": "submitted", "response": recovered,
                          "reconciled_at": now}
                submission_store.put(run_id, record)
                try:
                    data_volume.commit()
                except Exception:
                    pass
        if record.get("state") == "uncertain":
            if tool == "experiment_cancel":
                return {
                    "schema_version": 2, "status": "pending",
                    "human_summary": "provider受付が未確定のため、二重投入や誤った取消を避けて同じrunを照合中です。",
                    "machine_state": {"run_id": run_id, "state": "uncertain",
                                      "provider": record.get("provider"),
                                      "provider_resource_created": "unknown", "cleanup_state": "unknown"},
                    "next_allowed_actions": ["experiment_status"],
                    "blocking_reason": "SUBMISSION_OUTCOME_UNCONFIRMED",
                }
            return uncertain_submission_response(run_id, str(record.get("provider", "unknown")))
    if record.get("state") == "failed":
        return {
            "schema_version": 2, "status": "error",
            "human_summary": "providerへの投入に失敗しました。",
            "machine_state": {"run_id": run_id, "state": "failed", "provider": record["provider"],
                              "provider_resource_created": False, "cleanup_state": "confirmed"},
            "next_allowed_actions": [],
            "blocking_reason": str(record.get("error_code", "PROVIDER_OPERATION_FAILED")).upper(),
        }
    response = record.get("response")
    actual = response.get("machine_state", {}).get("provider_handle") if isinstance(response, dict) else None
    if isinstance(actual, dict):
        if actual.get("provider") == "kaggle":
            runtime_seconds = arguments.get("runtime_seconds")
            if type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 1800:
                from provider_adapter_core import AdapterError
                raise AdapterError("provider_handle_mismatch", 409)
            recorded_runtime = actual.get("runtime_seconds")
            if recorded_runtime is not None and recorded_runtime != runtime_seconds:
                from provider_adapter_core import AdapterError
                raise AdapterError("provider_handle_mismatch", 409)
            actual = {**actual, "runtime_seconds": runtime_seconds}
        return _service().observe(tool, {**arguments, "provider_handle": actual})
    if tool == "experiment_cancel":
        return {
            "schema_version": 2, "status": "blocked",
            "human_summary": "provider投入処理中のため、状態確定後に取消を再試行してください。",
            "machine_state": {"run_id": run_id, "state": record.get("state", "queued"),
                              "provider": record["provider"], "provider_handle": handle},
            "next_allowed_actions": ["experiment_status"],
            "blocking_reason": "SUBMISSION_IN_PROGRESS",
        }
    return {
        "schema_version": 2, "status": "pending",
        "human_summary": "provider投入処理中です。",
        "machine_state": {"run_id": run_id, "state": record.get("state", "queued"),
                          "provider": record["provider"], "provider_handle": handle},
        "next_allowed_actions": ["experiment_status", "experiment_cancel"],
        "blocking_reason": None,
    }


def _runpod_key() -> str:
    key = os.environ.get("RUNPOD_API_KEY", "")
    if not 20 <= len(key) <= 512 or re.search(r"[\s\x00-\x1f\x7f]", key):
        raise ValueError("runpod_not_configured")
    return key


def _runpod_relay(owner: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Perform one fixed RunPod operation under the signed Sites envelope.

    A create is claimed before network I/O and is never sent twice. Status and
    cancellation must match the owner, plan, run and provider job recorded by
    that claim. Read-only endpoint/catalog checks are also fixed operations;
    callers cannot supply a URL, endpoint, method or authorization header.
    """
    from runpod_relay import relay, upstream_path

    operation = arguments.get("operation")
    if operation in {"endpoint", "catalog"}:
        if set(arguments) != {"operation"}:
            raise ValueError("invalid_request")
        path = (f"/v2/serverless/{RUNPOD_ENDPOINT_ID}" if operation == "endpoint"
                else "/v2/catalog/gpus")
        status, body, _headers = relay("GET", path, f"Bearer {_runpod_key()}", b"")
        return {"status": status, "body": json.loads(body)}

    required = {"operation", "run_id", "plan_fingerprint"}
    if operation == "run":
        required.add("body")
    elif operation == "receipt":
        pass
    elif operation in {"status", "cancel"}:
        required.add("job_id")
    else:
        raise ValueError("invalid_operation")
    if set(arguments) != required:
        raise ValueError("invalid_request")
    run_id = arguments.get("run_id")
    fingerprint = arguments.get("plan_fingerprint")
    if (not isinstance(run_id, str) or re.fullmatch(r"[0-9a-f]{32}", run_id) is None or
            not isinstance(fingerprint, str) or re.fullmatch(r"[0-9a-f]{64}", fingerprint) is None):
        raise ValueError("invalid_execution_binding")
    binding = {
        "owner_binding_sha256": _submission_binding(owner),
        "plan_fingerprint": fingerprint,
    }
    claim_key = f"runpod:{run_id}"

    if operation == "receipt":
        record = submission_store.get(claim_key)
        if not isinstance(record, dict) or any(record.get(k) != v for k, v in binding.items()):
            raise ValueError("provider_handle_mismatch")
        response = record.get("response")
        if (record.get("state") == "completed" and isinstance(response, dict) and
                isinstance(response.get("status"), int) and 200 <= response["status"] < 300 and
                isinstance(response.get("body"), dict)):
            return {"state": "completed", "response": response["body"]}
        return {"state": "pending" if record.get("state") == "claimed" else "uncertain"}

    if operation == "run":
        request_body = arguments["body"]
        expected_input = request_body.get("input") if isinstance(request_body, dict) else None
        expected_policy = request_body.get("policy") if isinstance(request_body, dict) else None
        if (not isinstance(request_body, dict) or set(request_body) != {"input", "policy"} or not isinstance(expected_input, dict) or
                set(expected_input) != {"schema_version", "run_id", "plan_fingerprint", "nonce",
                                        "completion_key_b64", "completion_key_id", "source_sha",
                                        "image_digest", "execution_name"} or
                expected_input.get("schema_version") != 1 or expected_input.get("run_id") != run_id or
                expected_input.get("plan_fingerprint") != fingerprint or
                expected_input.get("execution_name") != f"gpu-control-{run_id[:12]}" or
                not isinstance(expected_policy, dict) or expected_policy != {
                    "executionTimeout": 30_000, "ttl": 300_000}):
            raise ValueError("invalid_execution_binding")
        claim = {**binding, "state": "claimed", "claimed_at": int(time.time())}
        inserted = submission_store.put(claim_key, claim, skip_if_exists=True)
        record = claim if inserted else submission_store.get(claim_key)
        if not isinstance(record, dict) or any(record.get(k) != v for k, v in binding.items()):
            raise ValueError("submission_identity_conflict")
        if not inserted:
            if record.get("state") == "completed" and isinstance(record.get("response"), dict):
                return record["response"]
            raise FileExistsError("runpod_submission_already_claimed")
        try:
            status, body, _headers = relay(
                "POST", upstream_path(RUNPOD_ENDPOINT_ID, "run", None),
                f"Bearer {_runpod_key()}", canonical_json_bytes(request_body))
            value = json.loads(body)
            response = {"status": status, "body": value}
            job_id = value.get("id") if 200 <= status < 300 and isinstance(value, dict) else None
            if job_id is not None and (not isinstance(job_id, str) or re.fullmatch(r"[A-Za-z0-9_-]{4,128}", job_id) is None):
                raise ValueError("invalid_response")
            submission_store.put(claim_key, {**claim, "state": "completed", "job_id": job_id,
                                             "response": response})
            return response
        except Exception:
            submission_store.put(claim_key, {**claim, "state": "uncertain"})
            raise

    record = submission_store.get(claim_key)
    job_id = arguments.get("job_id")
    if (not isinstance(record, dict) or any(record.get(k) != v for k, v in binding.items()) or
            record.get("state") != "completed" or record.get("job_id") != job_id or
            not isinstance(job_id, str) or re.fullmatch(r"[A-Za-z0-9_-]{4,128}", job_id) is None):
        raise ValueError("provider_handle_mismatch")
    method = "GET" if operation == "status" else "POST"
    status, body, _headers = relay(
        method, upstream_path(RUNPOD_ENDPOINT_ID, operation, job_id),
        f"Bearer {_runpod_key()}", b"")
    return {"status": status, "body": json.loads(body)}


@api.get("/v1/health")
def health() -> dict[str, Any]:
    try:
        key_id, _key = _auth_key()
    except RuntimeError:
        return {"ready": False, "provider_adapter": True, "auth_configured": False}
    return {"ready": True, "provider_adapter": True, "auth_configured": True,
            "key_id": key_id, "providers": ["kaggle", "huggingface_space", "modal_gpu"],
            "paid_fallback": False}


def _linux_readback_ready():
    return sys.platform == 'linux' and all(hasattr(os, name) for name in
        ('waitid', 'P_PID', 'WEXITED', 'WNOHANG', 'WNOWAIT'))


def _run_owner_kaggle_readback_worker(**options):
    """Read provider data without the adapter's authentication or other provider secrets."""
    scratch = bounded_chunk_scratch()
    if not _linux_readback_ready() or scratch is None:
        raise RuntimeError('owner_kaggle_scratch_unavailable')
    return readback_owner_kaggle(**options, trusted_root=scratch, timeout_seconds=12)


def _run_owner_kaggle_read_only_worker(**options):
    if options.get('operation') not in {'dataset', 'dataset_discover', 'kernel', 'status', 'output', 'chunk', 'page'}:
        raise ValueError('invalid_readback')
    return _run_owner_kaggle_readback_worker(**options)


def _run_owner_kaggle_quota_worker(**options):
    if options.get('operation') != 'quota':
        raise ValueError('invalid_readback')
    return _run_owner_kaggle_readback_worker(**options)


def _run_owner_kaggle_kernel_scope_worker(**options):
    if options.get('operation') != 'kernel_token':
        raise ValueError('invalid_readback')
    return _run_owner_kaggle_readback_worker(**options)


# Ordinary deployments do not require a Kaggle secret. Opting in to this
# unreleased worker is a deployment-time choice; admission remains separate.
owner_kaggle_readback_worker = None
owner_kaggle_quota_worker = None
owner_kaggle_kernel_scope_worker = None
_preserve_main = bool(os.environ.get('GPU_CONTROL_REUSE_PROVIDER_ADAPTER_API'))
if _preserve_main or os.environ.get('OWNER_KAGGLE_ISOLATED_READBACK_ENABLED') == 'true':
    _readback_ephemeral_admin = _preserve_main or os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') == 'true'
    def _readback_secrets(name):
        return [] if _readback_ephemeral_admin else [modal.Secret.from_name(name, required_keys=['KAGGLE_API_TOKEN'])]
    owner_kaggle_readback_worker = app.function(
        image=adapter_image,
        secrets=_readback_secrets('gpu-control-kaggle-read-only'),
        timeout=20, cpu=1, memory=1024, max_containers=2, retries=0,
        single_use_containers=True, restrict_modal_access=True,
    )(_run_owner_kaggle_read_only_worker)
    owner_kaggle_quota_worker = app.function(
        image=adapter_image,
        secrets=_readback_secrets('gpu-control-kaggle-dataset-only'),
        timeout=20, cpu=1, memory=1024, max_containers=2, retries=0,
        single_use_containers=True, restrict_modal_access=True,
    )(_run_owner_kaggle_quota_worker)
    owner_kaggle_kernel_scope_worker = app.function(
        image=adapter_image,
        secrets=_readback_secrets('gpu-control-kaggle-kernel-only'),
        timeout=20, cpu=1, memory=1024, max_containers=2, retries=0,
        single_use_containers=True, restrict_modal_access=True,
    )(_run_owner_kaggle_kernel_scope_worker)


def _isolated_owner_kaggle_readback(**options):
    if os.environ.get('OWNER_KAGGLE_SANDBOX_READBACK_ENABLED') == 'true':
        # The initial deployment supports only the separately verified
        # short-lived control-token mode. Never fall back on a broad root key.
        if os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') != 'true':
            raise RuntimeError('sandbox_readback_not_configured')
        from owner_kaggle_sandbox_readback import sandbox_readback
        image_id = os.environ.get('MODAL_IMAGE_ID', '')
        secret = _owner_kaggle_control_secret('gpu-control-kaggle-read-only', 180)
        return sandbox_readback(modal=modal, app=app, image_id=image_id, secret=secret,
                                ephemeral_admin=True, options=options)
    worker = (owner_kaggle_quota_worker if options.get('operation') == 'quota' else
              owner_kaggle_kernel_scope_worker if options.get('operation') == 'kernel_token' else
              owner_kaggle_readback_worker)
    if worker is None:
        raise RuntimeError('isolated_readback_unavailable')
    if os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') == 'true':
        # with_options replaces the function's secrets. The root credential and
        # other provider keys do not enter the single-use readback container.
        secret = _owner_kaggle_control_secret('gpu-control-kaggle-read-only', 180)
        worker = worker.with_options(secrets=[secret], env={'GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN':'true'})
    return worker.remote(**options)


def _dispatch_owner_kaggle_chunk(owner, tool, arguments):
    """Read only a signed, owner-bound Kaggle result in bounded scratch space."""
    options = validate_kaggle_chunk_request(owner, tool, arguments, account=KAGGLE_ACCOUNT)
    if options['operation'] == 'page' and os.environ.get('OWNER_KAGGLE_PAGE_READ_ENABLED') != 'true':
        raise RuntimeError('page_read_disabled')
    result = _isolated_owner_kaggle_readback(**options)
    if result.get('state') != 'succeeded':
        raise RuntimeError('owner_kaggle_readback_failed')
    return result


def _dispatch_owner_kaggle_status(owner, arguments):
    options = validate_kaggle_status_request(owner, arguments, account=KAGGLE_ACCOUNT)
    result = _isolated_owner_kaggle_readback(**options)
    if result == {'state':'error','reason':'KAGGLE_KERNEL_READ_FORBIDDEN'}:
        return result
    if result.get('state') not in {'staging', 'running', 'cleanup_pending'}:
        raise RuntimeError('owner_kaggle_readback_failed')
    return result


def _dispatch_owner_kaggle_output(owner, arguments):
    options = validate_kaggle_output_request(owner, arguments, account=KAGGLE_ACCOUNT)
    if os.environ.get('OWNER_KAGGLE_OUTPUT_READ_ENABLED') != 'true':
        raise RuntimeError('output_read_disabled')
    result = _isolated_owner_kaggle_readback(**options)
    if result.get('state') not in {'completed_gpu_unverified', 'failed', 'cleanup_pending'}:
        raise RuntimeError('owner_kaggle_readback_failed')
    return result


def _dispatch_owner_kaggle_dataset_recovery(owner, arguments):
    options = validate_kaggle_dataset_recovery_request(owner, arguments, account=KAGGLE_ACCOUNT)
    result = _isolated_owner_kaggle_readback(**options)
    if result.get('state') != 'verified':
        raise RuntimeError('owner_kaggle_readback_failed')
    return result


def _kernel_sender_diagnostic(sandbox, code=0):
    from owner_kaggle_kernel_entrypoint import SENDER_STAGE_CODES
    fallback = {}
    if type(code) is not int:
        return {}
    if code != 0:
        stage = next((key for key, value in SENDER_STAGE_CODES.items() if value == code), None)
        if not stage:
            return {}
        fallback = {'sender_stage': stage}
    logged = _kernel_sender_log(sandbox)
    if fallback and logged and logged['sender_stage'] != stage:
        return {}
    return logged or fallback


def _kernel_sender_log(sandbox):
    # Telemetry only. Neither completion nor proof that a retry is safe.
    try:
        line = ''
        for chunk in sandbox.stdout:
            if not isinstance(chunk, str) or len(line) + len(chunk) > 128:
                return {}
            line += chunk
        raw = json.loads(line)
        if raw.get('state') != 'uncertain' or raw.get('sender_stage') not in (
                'validate', 'identity', 'list', 'construct', 'sending', 'responded',
                'dataset_rejected', 'metadata_rejected', 'provider_error', 'response_unverified', 'version_reported'):
            return {}
        out = {'sender_stage': raw['sender_stage']}
        code = raw.get('http_status')
        if type(code) is int and code in (400,401,403,404,409,429):
            out['http_status'] = code
        return out
    except Exception:
        return {}


def _dispatch_owner_kaggle_sandbox_status(owner, arguments):
    """Read one deterministic control Sandbox; absence never proves cleanup."""
    if not isinstance(arguments, dict) or set(arguments) != {
            'run_id', 'plan_fingerprint', 'approved_plan', 'kaggle_sandbox_receipt'}:
        raise ValueError('invalid_sandbox_receipt')
    receipt = arguments['kaggle_sandbox_receipt']
    if (not isinstance(receipt, dict) or set(receipt) != {'owner','run_id','fingerprint','operation','binding_sha256'} or
            receipt['owner'] != owner or receipt['run_id'] != arguments['run_id'] or
            receipt['fingerprint'] != arguments['plan_fingerprint'] or
            receipt['operation'] not in {'kaggle_dataset_create','kaggle_kernel_push'} or
            not isinstance(receipt['binding_sha256'], str) or re.fullmatch(r'[a-f0-9]{64}', receipt['binding_sha256']) is None):
        raise ValueError('invalid_sandbox_receipt')
    from owner_kaggle_stage_lifecycle import _validate_identity
    _validate_identity(owner, arguments['run_id'], arguments['plan_fingerprint'], arguments['approved_plan'], KAGGLE_ACCOUNT)
    key = ('owner-kaggle-dataset-ticket:' if receipt['operation'] == 'kaggle_dataset_create'
           else 'owner-kaggle-kernel-ticket:') + receipt['run_id']
    tombstone = {'owner': owner, 'fingerprint': receipt['fingerprint'],
                 'binding_sha256': receipt['binding_sha256'], 'state':'precreate_blocked'}
    if submission_store.get(key) == tombstone:
        return {'state':'precreate_blocked', 'owner':owner, 'run_id':receipt['run_id'],
                'fingerprint':receipt['fingerprint'], 'operation':receipt['operation'],
                'binding_sha256':receipt['binding_sha256']}
    prefix = 'owner-kaggle-upload-' if receipt['operation'] == 'kaggle_dataset_create' else 'owner-kaggle-kernel-'
    try:
        expected_tags = {'gpu-control-run': receipt['run_id'], 'gpu-control-operation': receipt['operation'],
                         'gpu-control-binding': receipt['binding_sha256']}
        sandbox = modal.Sandbox.from_name(APP_NAME, prefix + receipt['run_id'], environment_name='main', include_terminated=True)
        tags = sandbox.get_tags()
        if not isinstance(tags, dict) or any(tags.get(k) != v for k, v in expected_tags.items()):
            return {'state': 'unknown'}
        sandbox_id, code = sandbox.object_id, sandbox.poll()
        if not isinstance(sandbox_id, str) or re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id) is None:
            return {'state': 'unknown'}
        if code is None:
            return {'state': 'running', 'sandbox_id': sandbox_id}
        if type(code) is int:
            diagnostic = (_kernel_sender_diagnostic(sandbox, code)
                          if receipt['operation'] == 'kaggle_kernel_push' else {})
            return {'state': 'stopped', 'sandbox_id': sandbox_id, **diagnostic}
    except Exception:
        pass
    return {'state': 'unknown'}


def _claim_owner_kaggle_ticket(owner, ticket, operation, ready):
    prefix = 'owner-kaggle-dataset-ticket:' if operation == 'kaggle_dataset_create' else 'owner-kaggle-kernel-ticket:'
    key = prefix + ticket['run_id']
    marker = {'owner':owner, 'fingerprint':ticket['fingerprint'], 'binding_sha256':ticket['binding_sha256'],
              'state':'claimed' if ready else 'precreate_blocked'}
    inserted = submission_store.put(key, marker, skip_if_exists=True) is True
    if not inserted and (ready or submission_store.get(key) != marker):
        raise ValueError('kaggle_ticket_already_consumed')
    if not ready:
        return {'state':'precreate_blocked', 'owner':owner, 'run_id':ticket['run_id'],
                'fingerprint':ticket['fingerprint'], 'operation':operation, 'binding_sha256':ticket['binding_sha256']}
    return None


def _dispatch_owner_kaggle_dataset_ticket(owner, arguments):
    """Consume one short-lived Sites/D1 send grant; no Sandbox exists yet."""
    if (not isinstance(arguments, dict) or set(arguments) !=
            {'run_id', 'plan_fingerprint', 'approved_plan', 'kaggle_dataset_send_ticket'}):
        raise ValueError('invalid_dataset_send_ticket')
    ticket, plan = arguments['kaggle_dataset_send_ticket'], arguments['approved_plan']
    if not isinstance(ticket, dict) or set(ticket) != {
            'owner', 'run_id', 'fingerprint', 'binding_sha256', 'dataset_id',
            'source_sha256', 'wheelhouse_sha256', 'issued_at', 'expires_at'}:
        raise ValueError('invalid_dataset_send_ticket')
    # Reuse the strict plan/owner/account/resource and hash validation.
    from owner_kaggle_adapter_readback import validate_kaggle_dataset_recovery_request
    validate_kaggle_dataset_recovery_request(owner, {
        'run_id': arguments['run_id'], 'plan_fingerprint': arguments['plan_fingerprint'],
        'approved_plan': plan, 'kaggle_dataset_receipt': {
            'owner': ticket['owner'], 'run_id': ticket['run_id'], 'fingerprint': ticket['fingerprint'],
            'commit': plan.get('commit') if isinstance(plan, dict) else None, 'account': KAGGLE_ACCOUNT,
            'dataset_id': ticket['dataset_id'], 'source_sha256': ticket['source_sha256'],
            'wheelhouse_sha256': ticket['wheelhouse_sha256']}}, account=KAGGLE_ACCOUNT)
    now = int(time.time())
    if (type(ticket['issued_at']) is not int or type(ticket['expires_at']) is not int or
            ticket['issued_at'] > now + 5 or ticket['issued_at'] < now - 30 or
            not now <= ticket['expires_at'] <= ticket['issued_at'] + 30 or
            ticket['expires_at'] <= ticket['issued_at']):
        raise ValueError('invalid_dataset_send_ticket')
    expected = {'owner': owner, 'run_id': ticket['run_id'], 'fingerprint': ticket['fingerprint'],
        'operation': 'kaggle_dataset_create', 'dataset_version': None,
        'descriptor': {'resource': ticket['dataset_id'], 'source_sha256': ticket['source_sha256'],
                       'wheelhouse_sha256': ticket['wheelhouse_sha256']}}
    digest = hashlib.sha256(canonical_json_bytes(expected)).hexdigest()
    if not isinstance(ticket['binding_sha256'], str) or not hmac.compare_digest(ticket['binding_sha256'], digest):
        raise ValueError('invalid_dataset_send_ticket')
    image_id = os.environ.get('MODAL_IMAGE_ID', '')
    ready = (_owner_kaggle_upload_worker_ready() and re.fullmatch(r'im-[A-Za-z0-9]{8,128}', image_id) is not None
             and plan.get('image_digest') == image_id)
    image = secret = None
    ephemeral_admin = os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') == 'true'
    if ready:
        try:
            image = modal.Image.from_id(image_id)
            upload_seconds = plan.get('dataset_upload_runtime_seconds')
            if type(upload_seconds) is not int or upload_seconds not in (60, 300):
                raise ValueError('invalid_upload_runtime')
            secret = _owner_kaggle_control_secret('gpu-control-kaggle-dataset-only', upload_seconds + 120)
            ready = image is not None and secret is not None
        except Exception:
            ready = False
    # The atomic marker fences any competing sender even when release is off.
    blocked = _claim_owner_kaggle_ticket(owner, ticket, 'kaggle_dataset_create', ready)
    if blocked is not None:
        return blocked
    from custom_training_sandbox import create_owner_kaggle_upload_sandbox
    # Only a dedicated scoped credential or an ephemeral control credential
    # enters this fixed worker; the root and other provider secrets stay out.
    sandbox = create_owner_kaggle_upload_sandbox(plan, ticket, app=app, image=image,
        source_volume=custom_source_volume, create=modal.Sandbox.create, kaggle_secret=secret,
        ephemeral_admin=ephemeral_admin)
    sandbox_id = getattr(sandbox, 'object_id', None)
    # Creating a sandbox is not evidence of upload or cleanup.
    return {'state': 'uncertain', **({'sandbox_id': sandbox_id} if isinstance(sandbox_id, str) and
        re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id) else {})}


def _validate_owner_kaggle_verify_ticket(owner, arguments):
    """Bind a signed verifier request to the original Dataset create claim."""
    if (not isinstance(arguments, dict) or set(arguments) !=
            {'run_id','plan_fingerprint','approved_plan','kaggle_verify_ticket'}):
        raise ValueError('invalid_verify_ticket')
    t, plan = arguments['kaggle_verify_ticket'], arguments['approved_plan']
    if not isinstance(t, dict) or set(t) != {'owner','run_id','fingerprint','binding_sha256',
            'dataset_id','dataset_version','source_sha256','wheelhouse_sha256','issued_at','expires_at'}:
        raise ValueError('invalid_verify_ticket')
    from owner_kaggle_adapter_readback import validate_kaggle_dataset_recovery_request
    validate_kaggle_dataset_recovery_request(owner, {'run_id':arguments['run_id'],
        'plan_fingerprint':arguments['plan_fingerprint'], 'approved_plan':plan, 'kaggle_dataset_receipt':{
            'owner':t['owner'],'run_id':t['run_id'],'fingerprint':t['fingerprint'],
            'commit':plan.get('commit') if isinstance(plan,dict) else None,'account':KAGGLE_ACCOUNT,
            'dataset_id':t['dataset_id'],'source_sha256':t['source_sha256'],'wheelhouse_sha256':t['wheelhouse_sha256']}},
        account=KAGGLE_ACCOUNT)
    now = int(time.time())
    if (type(t['dataset_version']) is not int or t['dataset_version'] != 1 or
            type(t['issued_at']) is not int or type(t['expires_at']) is not int or
            t['issued_at'] > now + 5 or t['issued_at'] < now - 30 or
            not now <= t['expires_at'] <= t['issued_at'] + 30 or t['expires_at'] <= t['issued_at']):
        raise ValueError('invalid_verify_ticket')
    descriptor = {'resource':t['dataset_id'],'source_sha256':t['source_sha256'],'wheelhouse_sha256':t['wheelhouse_sha256']}
    expected = {'owner':owner,'run_id':t['run_id'],'fingerprint':t['fingerprint'],
        'operation':'kaggle_dataset_create','dataset_version':None,'descriptor':descriptor}
    digest = hashlib.sha256(canonical_json_bytes(expected)).hexdigest()
    if not isinstance(t['binding_sha256'],str) or not hmac.compare_digest(t['binding_sha256'],digest):
        raise ValueError('invalid_verify_ticket')
    return plan,t


def _dispatch_owner_kaggle_verify_ticket(owner, arguments):
    """Consume a single verifier ticket; a lost response never retries."""
    plan,t = _validate_owner_kaggle_verify_ticket(owner,arguments)
    image_id = os.environ.get('MODAL_IMAGE_ID','')
    ready = (_owner_kaggle_sender_configured('OWNER_KAGGLE_VERIFY_SENDER_ENABLED') and
             re.fullmatch(r'im-[A-Za-z0-9]{8,128}',image_id) is not None and plan.get('image_digest') == image_id)
    image = secret = None
    ephemeral_admin = os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') == 'true'
    if ready:
        try:
            image = modal.Image.from_id(image_id)
            seconds = plan.get('dataset_verification_runtime_seconds')
            if type(seconds) is not int or not 30 <= seconds <= 600:
                raise ValueError('invalid_verify_runtime')
            secret = _owner_kaggle_control_secret('gpu-control-kaggle-read-only', max(60, seconds + 120))
            ready = image is not None and secret is not None
        except Exception:
            ready = False
    key = 'owner-kaggle-verify-ticket:' + t['run_id']
    marker = {'owner':owner,'fingerprint':t['fingerprint'],'binding_sha256':t['binding_sha256'],
              'state':'claimed' if ready else 'precreate_blocked'}
    inserted = submission_store.put(key,marker,skip_if_exists=True) is True
    if not inserted and (ready or submission_store.get(key) != marker):
        raise ValueError('kaggle_ticket_already_consumed')
    if not ready:
        return {'state':'precreate_blocked','owner':owner,'run_id':t['run_id'],
                'fingerprint':t['fingerprint'],'operation':'kaggle_dataset_verify','binding_sha256':t['binding_sha256']}
    from custom_training_sandbox import create_owner_kaggle_verify_sandbox
    sandbox = create_owner_kaggle_verify_sandbox(plan,t,app=app,image=image,create=modal.Sandbox.create,
                                                   kaggle_read_secret=secret,ephemeral_admin=ephemeral_admin)
    sandbox_id = getattr(sandbox,'object_id',None)
    return {'state':'uncertain', **({'sandbox_id':sandbox_id} if isinstance(sandbox_id,str) and
        re.fullmatch(r'sb-[A-Za-z0-9]{8,128}',sandbox_id) else {})}


def _dispatch_owner_kaggle_export_start(owner, arguments):
    """Start only a signed Site-side durable export claim; never retry here."""
    if (os.environ.get('OWNER_KAGGLE_EXPORT_SENDER_ENABLED') != 'true' or
            os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') != 'true' or
            not isinstance(arguments, dict) or arguments.get('kaggle_export_start') is not True):
        raise ValueError('export_not_configured')
    request = {key: value for key, value in arguments.items() if key != 'kaggle_export_start'}
    repo = os.environ.get('OWNER_KAGGLE_EXPORT_HF_REPO', '')
    image_id = os.environ.get('MODAL_IMAGE_ID', '')
    hf_token = os.environ.get('HF_ARTIFACT_WRITE_TOKEN', '')
    if (not isinstance(hf_token, str) or not 1 <= len(hf_token) <= 8192 or
            hf_token != hf_token.strip() or any(ch.isspace() for ch in hf_token) or
            re.fullmatch(r'im-[A-Za-z0-9]{8,128}', image_id) is None):
        raise ValueError('export_not_configured')
    from owner_kaggle_adapter_readback import validate_kaggle_checkpoint_export_request
    validate_kaggle_checkpoint_export_request(owner, request, account=KAGGLE_ACCOUNT, artifact_repo=repo)
    from owner_kaggle_export_control import begin_export_once
    from owner_kaggle_export_sandbox import start_export_sandbox
    def launch():
        kaggle_secret = _owner_kaggle_control_secret('gpu-control-kaggle-read-only', 480)
        hf_secret = modal.Secret.from_dict({'HF_ARTIFACT_WRITE_TOKEN': hf_token})
        return start_export_sandbox(modal=modal, app=app, image_id=image_id, owner=owner,
            arguments=request, account=KAGGLE_ACCOUNT, artifact_repo=repo,
            kaggle_secret=kaggle_secret, hf_secret=hf_secret, ephemeral_admin=True)
    return begin_export_once(owner=owner, arguments=request, account=KAGGLE_ACCOUNT,
                             artifact_repo=repo, store=submission_store, launch=launch)


def _dispatch_owner_kaggle_export_inspect(owner, arguments):
    """Recover a signed owner's exact sender without creating or stopping it."""
    if not isinstance(arguments, dict) or arguments.get('kaggle_export_inspect') is not True:
        raise ValueError('invalid_export_request')
    request = {key: value for key, value in arguments.items() if key != 'kaggle_export_inspect'}
    repo = os.environ.get('OWNER_KAGGLE_EXPORT_HF_REPO', '')
    from owner_kaggle_adapter_readback import validate_kaggle_checkpoint_export_request
    validated = validate_kaggle_checkpoint_export_request(owner, request, account=KAGGLE_ACCOUNT, artifact_repo=repo)
    run_id, fingerprint, binding = request['run_id'], request['plan_fingerprint'], validated['export_binding']
    marker = {'owner':owner, 'run_id':run_id, 'plan_fingerprint':fingerprint,
              'binding_sha256':binding, 'state':'claimed'}
    recorded = submission_store.get('owner-kaggle-export:' + run_id)
    # Expired/missing markers permit only deterministic tagged inspection.
    if recorded is not None and recorded != marker:
        return {'state':'uncertain'}
    from owner_kaggle_export_sender import inspect_export_sender
    value = inspect_export_sender(owner=owner, run_id=run_id, fingerprint=fingerprint, binding=binding,
        lookup=lambda name: modal.Sandbox.from_name(APP_NAME, name, environment_name='main', include_terminated=True))
    return {**value, 'owner':owner, 'run_id':run_id, 'plan_fingerprint':fingerprint, 'binding_sha256':binding}


def _dispatch_owner_kaggle_export_reconcile(owner, arguments):
    """Read the exact stopped sender's bounded receipt without uploading again."""
    if not isinstance(arguments, dict):
        raise ValueError('invalid_export_request')
    sandbox_id = arguments.get('kaggle_export_reconcile')
    if not isinstance(sandbox_id, str) or re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id) is None:
        raise ValueError('invalid_export_request')
    request = {key:value for key,value in arguments.items() if key != 'kaggle_export_reconcile'}
    repo = os.environ.get('OWNER_KAGGLE_EXPORT_HF_REPO', '')
    from owner_kaggle_adapter_readback import validate_kaggle_checkpoint_export_request
    validated = validate_kaggle_checkpoint_export_request(owner, request, account=KAGGLE_ACCOUNT, artifact_repo=repo)
    run_id, fingerprint, binding = request['run_id'], request['plan_fingerprint'], validated['export_binding']
    marker = {'owner':owner,'run_id':run_id,'plan_fingerprint':fingerprint,'binding_sha256':binding,'state':'claimed'}
    recorded = submission_store.get('owner-kaggle-export:' + run_id)
    if recorded is not None and recorded != marker:
        return {'state':'uncertain'}
    from owner_kaggle_export_sender import reconcile_export_sender
    result = reconcile_export_sender(owner=owner, run_id=run_id, fingerprint=fingerprint, binding=binding,
        lookup=lambda name: modal.Sandbox.from_name(APP_NAME, name, environment_name='main', include_terminated=True),
        artifact_repo=repo, source_sha=validated['source_sha'], descriptor=validated['descriptor'],
        expected_sandbox_id=sandbox_id)
    return {**result,'owner':owner,'run_id':run_id,'plan_fingerprint':fingerprint,'binding_sha256':binding}


def _inspect_owner_kaggle_verify_sandbox(owner, arguments):
    """Inspect the exact named verifier; never create or restart it."""
    if (not isinstance(arguments,dict) or set(arguments) !=
            {'run_id','plan_fingerprint','approved_plan','kaggle_verify_receipt'} or
            not isinstance(arguments['kaggle_verify_receipt'],dict)):
        raise ValueError('invalid_verify_receipt')
    receipt = arguments['kaggle_verify_receipt']
    if set(receipt) != {'owner','run_id','fingerprint','binding_sha256','dataset_id','dataset_version',
                        'source_sha256','wheelhouse_sha256'}:
        raise ValueError('invalid_verify_receipt')
    # Status uses the durable receipt rather than the expired send ticket.
    now = int(time.time())
    _,t = _validate_owner_kaggle_verify_ticket(owner, {'run_id':arguments['run_id'],
        'plan_fingerprint':arguments['plan_fingerprint'],'approved_plan':arguments['approved_plan'],
        'kaggle_verify_ticket':{**receipt,'issued_at':now,'expires_at':now+30}})
    key = 'owner-kaggle-verify-ticket:' + t['run_id']
    claimed = {'owner':owner,'fingerprint':t['fingerprint'],'binding_sha256':t['binding_sha256'],'state':'claimed'}
    recorded = submission_store.get(key)
    if recorded == {**claimed,'state':'precreate_blocked'}:
        return {'state':'precreate_blocked','owner':owner,'run_id':t['run_id'],
                'fingerprint':t['fingerprint'],'operation':'kaggle_dataset_verify','binding_sha256':t['binding_sha256']}
    # A signed, D1-derived receipt can recover an expired adapter marker,
    # but may only inspect the deterministic tagged Sandbox, never create it.
    if recorded is not None and recorded != claimed:
        return {'state':'unknown'}
    try:
        sandbox = modal.Sandbox.from_name(APP_NAME,'owner-kaggle-verify-'+t['run_id'],
                                           environment_name='main',include_terminated=True)
        tags=sandbox.get_tags()
        if (not isinstance(tags,dict) or tags.get('gpu-control-run') != t['run_id'] or
                tags.get('gpu-control-operation') != 'kaggle_dataset_verify' or
                tags.get('gpu-control-binding') != t['binding_sha256']):
            return {'state':'unknown'}
        sandbox_id,code=sandbox.object_id,sandbox.poll()
        if not isinstance(sandbox_id,str) or re.fullmatch(r'sb-[A-Za-z0-9]{8,128}',sandbox_id) is None:
            return {'state':'unknown'}
        if code is None:
            return {'state':'running','sandbox_id':sandbox_id}
        if type(code) is not int:
            return {'state':'unknown'}
        stopped_unverified = {'state':'stopped_unverified', 'sandbox_id':sandbox_id,
                              'binding_sha256':t['binding_sha256'], 'cleanup':'unknown'}
        if code != 0:
            return stopped_unverified
        output=bytearray()
        for chunk in sandbox.stdout:
            raw=chunk.encode('utf-8') if isinstance(chunk,str) else bytes(chunk)
            if len(output)+len(raw)>8192:
                return stopped_unverified
            output.extend(raw)
        try:
            result=json.loads(bytes(output).decode('utf-8'))
        except (ValueError,UnicodeError):
            return stopped_unverified
        expected={'state':'verified','run_id':t['run_id'],'dataset_id':t['dataset_id'],'version':1,
            'source_sha256':t['source_sha256'],'wheelhouse_sha256':t['wheelhouse_sha256'],
            'binding_sha256':t['binding_sha256']}
        if code != 0 or not isinstance(result,dict) or type(result.get('version')) is not int or result != expected:
            return stopped_unverified
        # Process termination and complete run cleanup are different facts.
        return {'state':'verified','sandbox_state':'stopped','sandbox_id':sandbox_id,
                'dataset_id':t['dataset_id'],'dataset_version':1,'source_sha256':t['source_sha256'],
                'wheelhouse_sha256':t['wheelhouse_sha256'],'binding_sha256':t['binding_sha256'],
                'cleanup':'unknown'}
    except Exception:
        return {'state':'unknown'}


def _dispatch_owner_kaggle_kernel_ticket(owner, arguments):
    """Consume a signed Sites/D1 kernel claim; readiness stays disabled."""
    if (not isinstance(arguments, dict) or set(arguments) !=
            {'run_id', 'plan_fingerprint', 'approved_plan', 'kaggle_kernel_send_ticket'}):
        raise ValueError('invalid_kernel_send_ticket')
    t, plan = arguments['kaggle_kernel_send_ticket'], arguments['approved_plan']
    if (not isinstance(t, dict) or set(t) != {'owner', 'run_id', 'fingerprint', 'binding_sha256',
            'dataset_id', 'dataset_version', 'kernel_id', 'runner_sha256', 'issued_at', 'expires_at'} or
            not isinstance(plan, dict) or plan.get('run_id') != arguments['run_id'] or
            plan.get('provider') != 'kaggle' or plan.get('execution_kind') != 'owner_selected_python' or
            plan.get('kaggle_owner') != KAGGLE_ACCOUNT or t['owner'] != owner or
            t['run_id'] != arguments['run_id'] or t['fingerprint'] != arguments['plan_fingerprint'] or
            not isinstance(t['run_id'], str) or re.fullmatch(r'[a-f0-9]{32}', t['run_id']) is None or
            not isinstance(t['fingerprint'], str) or re.fullmatch(r'[a-f0-9]{64}', t['fingerprint']) is None or
            t['dataset_id'] != f"{KAGGLE_ACCOUNT}/gc-source-{t['run_id']}" or
            t['kernel_id'] != f"{KAGGLE_ACCOUNT}/gc-run-{t['run_id']}" or
            type(t['dataset_version']) is not int or t['dataset_version'] != 1 or
            not isinstance(t['runner_sha256'], str) or re.fullmatch(r'[a-f0-9]{64}', t['runner_sha256']) is None):
        raise ValueError('invalid_kernel_send_ticket')
    now = int(time.time())
    if (type(t['issued_at']) is not int or type(t['expires_at']) is not int or
            t['issued_at'] > now + 5 or t['issued_at'] < now - 30 or
            not now <= t['expires_at'] <= t['issued_at'] + 30 or t['expires_at'] <= t['issued_at']):
        raise ValueError('invalid_kernel_send_ticket')
    expected = {'owner': owner, 'run_id': t['run_id'], 'fingerprint': t['fingerprint'],
        'operation': 'kaggle_kernel_push', 'dataset_version': t['dataset_version'],
        'descriptor': {'resource': t['kernel_id'], 'dataset_id': t['dataset_id'],
            'dataset_version': t['dataset_version'], 'runner_sha256': t['runner_sha256']}}
    digest = hashlib.sha256(canonical_json_bytes(expected)).hexdigest()
    if not isinstance(t['binding_sha256'], str) or not hmac.compare_digest(t['binding_sha256'], digest):
        raise ValueError('invalid_kernel_send_ticket')
    image_id = os.environ.get('MODAL_IMAGE_ID', '')
    ready = (_owner_kaggle_kernel_worker_ready() and re.fullmatch(r'im-[A-Za-z0-9]{8,128}', image_id) is not None
             and plan.get('image_digest') == image_id)
    image = secret = None
    ephemeral_admin = os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') == 'true'
    if ready:
        try:
            image = modal.Image.from_id(image_id)
            # Resolve the trusted subpath mount before the single-use claim.
            custom_source_volume.hydrate()
            if not re.fullmatch(r'vo-[a-zA-Z0-9]{8,128}', custom_source_volume.object_id):
                raise ValueError('invalid_kaggle_kernel_volume')
            secret = _owner_kaggle_control_secret('gpu-control-kaggle-kernel-only', 180)
            ready = image is not None and secret is not None
        except Exception:
            ready = False
    blocked = _claim_owner_kaggle_ticket(owner, t, 'kaggle_kernel_push', ready)
    if blocked is not None:
        return blocked
    from custom_training_sandbox import create_owner_kaggle_kernel_sandbox
    sandbox = create_owner_kaggle_kernel_sandbox(plan, t, app=app, image=image,
        source_volume=custom_source_volume, create=modal.Sandbox.create, kaggle_secret=secret,
        ephemeral_admin=ephemeral_admin)
    sandbox_id = getattr(sandbox, 'object_id', None)
    return {'state': 'uncertain', **({'sandbox_id': sandbox_id} if isinstance(sandbox_id, str) and
        re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id) else {})}


_owner_kaggle_token_cache = EphemeralControlTokenCache()


def _owner_kaggle_control_secret(named_secret, ttl_seconds):
    """Use a short-lived, broad role only for fixed control-plane workers.

    This role is not resource-scoped and must never be provided to a Kaggle
    notebook or owner code. The normal path retains separately scoped secrets.
    """
    if os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') != 'true':
        return modal.Secret.from_name(named_secret, required_keys=['KAGGLE_API_TOKEN'])
    from owner_kaggle_token_guard import mint_trusted_ephemeral_admin
    child = _owner_kaggle_token_cache.get(os.environ.get('KAGGLE_API_TOKEN', ''), KAGGLE_ACCOUNT,
                                          ttl_seconds, mint_trusted_ephemeral_admin)
    return modal.Secret.from_dict({'KAGGLE_API_TOKEN': child})


def _owner_kaggle_kernel_worker_ready():
    return _owner_kaggle_sender_configured('OWNER_KAGGLE_KERNEL_SENDER_ENABLED')


def _owner_kaggle_upload_worker_ready():
    return _owner_kaggle_sender_configured('OWNER_KAGGLE_DATASET_SENDER_ENABLED')


def _owner_kaggle_sender_configured(flag):
    """Configuration evidence only; token scope and quota are checked separately."""
    image_id = os.environ.get('MODAL_IMAGE_ID', '')
    return (os.environ.get('OWNER_KAGGLE_SENDER_RELEASE_ENABLED') == 'true' and
            os.environ.get('OWNER_KAGGLE_ADMISSION_ENABLED') == 'true' and
            os.environ.get(flag) == 'true' and
            re.fullmatch(r'im-[A-Za-z0-9]{8,128}', image_id) is not None and
            custom_source_volume is not None and
            callable(getattr(getattr(modal, 'Sandbox', None), 'create', None)) and
            callable(getattr(getattr(modal, 'Image', None), 'from_id', None)) and
            callable(getattr(getattr(modal, 'Secret', None), 'from_name', None)))


def _owner_kaggle_verifier_worker_ready():
    # from_name is lazy. Hydration asks Modal to resolve the exact Secret and
    # assert the required key exists, without reading or exposing its value.
    if not _owner_kaggle_sender_configured('OWNER_KAGGLE_VERIFY_SENDER_ENABLED'):
        return False
    if os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') == 'true':
        # Configuration evidence only; the API process independently mints
        # and verifies the role before any verifier Sandbox is created.
        return callable(getattr(modal.Secret, 'from_dict', None))
    try:
        secret = modal.Secret.from_name('gpu-control-kaggle-read-only',required_keys=['KAGGLE_API_TOKEN'])
        secret.hydrate()
        return True
    except Exception:
        return False


def _dispatch_owner_kaggle_readiness(arguments):
    if (not isinstance(arguments, dict) or set(arguments) != {'owner_kaggle_readiness'} or
            not isinstance(arguments['owner_kaggle_readiness'], dict) or
            set(arguments['owner_kaggle_readiness']) != {'runtime_seconds'} or
            type(arguments['owner_kaggle_readiness']['runtime_seconds']) is not int or
            not 1 <= arguments['owner_kaggle_readiness']['runtime_seconds'] <= 3000):
        raise ValueError('invalid_kaggle_readiness')
    remaining, personal_namespace_verified, personal_dataset_scopes_verified, personal_kernel_scopes_verified = None, False, False, False
    trusted_ephemeral_admin_verified = False
    credential_retry_after = None
    credential_rate_limit_operation = None
    scratch_unavailable = False
    dataset_ready = _owner_kaggle_upload_worker_ready()
    kernel_ready = _owner_kaggle_kernel_worker_ready()
    sandbox_readback_ready = (os.environ.get('OWNER_KAGGLE_SANDBOX_READBACK_ENABLED') == 'true' and
                              os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') == 'true')
    output_ready = (os.environ.get('OWNER_KAGGLE_OUTPUT_READ_ENABLED') == 'true' and
                    (owner_kaggle_readback_worker is not None or sandbox_readback_ready))
    if (os.environ.get('OWNER_KAGGLE_ADMISSION_ENABLED') == 'true' and
            dataset_ready and kernel_ready and output_ready):
        try:
            # Each worker has its own timeout. Run independent checks together
            # so the readiness request is not their sum in the common case.
            with ThreadPoolExecutor(max_workers=2) as pool:
                quota_future = pool.submit(_isolated_owner_kaggle_readback, operation='quota', owner=KAGGLE_ACCOUNT)
                kernel_future = pool.submit(_isolated_owner_kaggle_readback, operation='kernel_token', owner=KAGGLE_ACCOUNT)
                quota, kernel = quota_future.result(), kernel_future.result()
            if (quota.get('state') == 'ok' and type(quota.get('remaining_seconds')) is int and
                    0 <= quota['remaining_seconds'] <= 315360000):
                remaining = quota['remaining_seconds']
                personal_namespace_verified = quota.get('personal_namespace_verified') is True
                personal_dataset_scopes_verified = personal_namespace_verified and quota.get('personal_dataset_scopes_verified') is True
                personal_kernel_scopes_verified = (kernel.get('state') == 'ok' and
                    kernel.get('personal_kernel_scopes_verified') is True)
                trusted_ephemeral_admin_verified = (os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') == 'true' and
                    personal_namespace_verified and quota.get('trusted_ephemeral_admin_verified') is True and
                    kernel.get('state') == 'ok' and kernel.get('trusted_ephemeral_admin_verified') is True)
        except KaggleTokenRateLimited as error:
            credential_retry_after = error.retry_after_seconds
            credential_rate_limit_operation = error.operation
        except RuntimeError as error:
            # Return only this fixed internal classification, never provider
            # exception text. A missing scratch boundary is not a quota error.
            scratch_unavailable = str(error) == 'owner_kaggle_scratch_unavailable'
        except Exception:
            pass
    return {'schema_version': 2, 'status': 'ok', 'human_summary': 'Kaggle GPU利用枠の確認結果です。' if remaining is not None else 'Kaggle GPU利用枠を確認できません。',
        'machine_state': {'owner_kaggle_stage': {
            'admission_enabled': os.environ.get('OWNER_KAGGLE_ADMISSION_ENABLED') == 'true',
            'account': KAGGLE_ACCOUNT,
            # The personal namespace must match even when an explicitly
            # configured ephemeral control credential is used.
            'personal_namespace_verified': personal_namespace_verified,
            'personal_dataset_scopes_verified': personal_dataset_scopes_verified,
            'personal_kernel_scopes_verified': personal_kernel_scopes_verified,
            'trusted_ephemeral_admin_verified': trusted_ephemeral_admin_verified,
            'credential_mode': ('trusted_ephemeral_admin' if
                os.environ.get('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED') == 'true' else 'separate_scopes'),
            'credential_state': ('rate_limited' if credential_retry_after is not None else 'verified'
                if trusted_ephemeral_admin_verified or personal_dataset_scopes_verified and personal_kernel_scopes_verified
                else 'unknown'),
            'credential_retry_after_seconds': credential_retry_after,
            'credential_rate_limit_operation': credential_rate_limit_operation,
            'scratch_state': 'unavailable' if scratch_unavailable else 'unknown',
            # Configuration/readiness evidence only, not proof of live provider access.
            'dataset_sender_ready': dataset_ready,
            'kernel_sender_ready': kernel_ready,
            'verifier_sender_ready': _owner_kaggle_verifier_worker_ready(),
            'output_reader_ready': output_ready,
            # Scopes do not prove resource IAM or every fine-grained permission.
            'account_authorized': False,
            'quota_scope': 'authenticated_user', 'quota_remaining_seconds': remaining,
            'quota_state': ('unknown' if remaining is None else 'sufficient'
                if remaining >= arguments['owner_kaggle_readiness']['runtime_seconds'] else 'insufficient'),
            'free_quota_available': remaining is not None and remaining >= arguments['owner_kaggle_readiness']['runtime_seconds'],
            # Modal injects this reserved variable for the running container.
            # The stage worker must independently match it before sandbox creation.
            'stage_image_digest': (os.environ.get('MODAL_IMAGE_ID')
                if re.fullmatch(r'im-[A-Za-z0-9]{8,128}', os.environ.get('MODAL_IMAGE_ID', '')) else None),
            'control_plane_sha': os.environ.get('MAP_TRAINING_CONTROL_PLANE_SHA'),
        }}, 'next_allowed_actions': [], 'blocking_reason': None}


def _private_space_observation(api, expected):
    # Hub metadata only. Never contact the app URL or wake a sleeping Space.
    try:
        repo = expected + '/gpu-control-owner-eval'
        info = api.space_info(repo, timeout=4)
        if (info.private is not True or info.id.lower() != repo.lower() or
                not re.fullmatch(r'[a-f0-9]{40}', info.sha)):
            return {'space_access': 'unverified'}
        stage = str(info.runtime.stage)
        return {'space_access':'verified', 'space_revision':info.sha,
                'space_stage':stage if stage in {'RUNNING','SLEEPING','PAUSED','BUILDING','RUNTIME_ERROR','BUILD_ERROR'} else 'UNKNOWN',
                'zero_gpu_configured': 'zero-a10g' in (info.runtime.hardware, info.runtime.requested_hardware)}
    except Exception:
        return {'space_access':'unverified'}


def _dispatch_owner_hf_readiness(arguments, *, observed_seconds=None):
    """Read-only quota observation; never authorizes or dispatches a job."""
    import math
    if (not isinstance(arguments, dict) or set(arguments) != {'owner_hf_readiness'} or
            not isinstance(arguments['owner_hf_readiness'], dict) or
            set(arguments['owner_hf_readiness']) not in ({'runtime_seconds'}, {'runtime_seconds','expected_space_revision'},
                {'runtime_seconds','expected_space_revision','receiver_digest'}) or
            ('receiver_digest' in arguments['owner_hf_readiness'] and
             (not isinstance(arguments['owner_hf_readiness']['receiver_digest'],str) or
              not re.fullmatch('hf-python-sha256:[a-f0-9]{64}',arguments['owner_hf_readiness']['receiver_digest']))) or
            ('expected_space_revision' in arguments['owner_hf_readiness'] and
             (not isinstance(arguments['owner_hf_readiness']['expected_space_revision'], str) or
              not re.fullmatch('[a-f0-9]{40}', arguments['owner_hf_readiness']['expected_space_revision']))) or
            type(arguments['owner_hf_readiness']['runtime_seconds']) is not int or
            not 1 <= arguments['owner_hf_readiness']['runtime_seconds'] <= 60):
        raise ValueError('invalid_hf_readiness')
    state, account_match, space = 'unknown', False, {}
    expected = os.environ.get('OWNER_HF_EXPECTED_ACCOUNT', '')
    if (os.environ.get('OWNER_HF_QUOTA_READ_ENABLED') == 'true' and
            os.environ.get('OWNER_HF_SEPARATE_SECRET_ENABLED') == 'true' and
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}', expected)):
        try:
            # This read-only token belongs to the owner's private Space;
            # do not replace the legacy registered-workload credential.
            from huggingface_hub import HfApi
            token = os.environ.get('HF_TOKEN', '')
            if not token or token != token.strip() or len(token) > 4096 or any(c.isspace() for c in token):
                raise ValueError('owner_hf_credential_unavailable')
            api = HfApi(token=token)
            identity = api.whoami(token=token)
            account_match = (isinstance(identity, dict) and identity.get('type') == 'user' and
                isinstance(identity.get('name'), str) and identity['name'].lower() == expected.lower())
            if account_match:
                space = _private_space_observation(api, expected)
            quota = api.get_zero_gpu_quota(token=token) if account_match else None
            remaining = getattr(quota, 'remaining', None)
            used = getattr(quota, 'overquota_used', None)
            if (isinstance(remaining, (int, float)) and not isinstance(remaining, bool) and
                    math.isfinite(remaining) and 0 <= remaining <= 315360000 and
                    isinstance(used, (int, float)) and not isinstance(used, bool) and
                    math.isfinite(used) and used >= 0):
                state = ('unsafe' if used != 0 else 'sufficient' if
                    remaining >= arguments['owner_hf_readiness']['runtime_seconds'] else 'insufficient')
                if state == 'sufficient' and observed_seconds is not None:
                    observed_seconds.append(int(remaining))
            revision = arguments['owner_hf_readiness'].get('expected_space_revision')
            if account_match and revision and state == 'sufficient':
                from owner_hf_channel import observe_receipt_channel
                receiver=arguments['owner_hf_readiness'].get('receiver_digest')
                space['receipt_channel'] = observe_receipt_channel(expected, revision, space, receiver_digest=receiver)
        except Exception:
            pass  # No provider exception or credential is returned to the client.
    return {'schema_version': 2, 'status': 'ok', 'human_summary': 'ZeroGPU利用枠の読み取り結果です。',
        'machine_state': {'owner_hf_readiness': {'quota_state': state,
            'quota_observation_only': True, 'provider_cost_cap_verified': False,
            'configured_account_match': account_match, **space,
            'isolation_verified': False, 'execution_available': False}},
        'next_allowed_actions': [], 'blocking_reason': None}


def _owner_hf_release_check(owner, request):
    """One quota read per preflight. Never grant an execution on a balance read."""
    from owner_hf_dispatch import release
    observed = {}
    def observe(plan):
        seconds = []
        response = _dispatch_owner_hf_readiness({'owner_hf_readiness': {
            'runtime_seconds': plan['runtime_seconds'],
            'expected_space_revision': plan['expected_space_revision'],
            'receiver_digest': plan['image_digest']}}, observed_seconds=seconds)
        state = response['machine_state']['owner_hf_readiness']
        observed['owner_hf_readiness'] = state
        if (len(seconds) == 1 and state.get('configured_account_match') is True and
                state.get('quota_state') == 'sufficient' and state.get('receipt_channel') == 'receiver_verified' and
                state.get('space_stage') == 'RUNNING' and state.get('zero_gpu_configured') is True and
                state.get('space_revision') == plan['expected_space_revision']):
            return seconds[0]
        return None
    evidence = release(submission_store, owner, request, allow_capacity=True, observe=observe)
    if evidence and 'included_control' in evidence and not observed:
        observe(json.loads(request['saved_plan_json']))
    return {'schema_version':2, 'status':'ok' if evidence else 'blocked',
            'human_summary':'ZeroGPU評価条件を確認しました。' if evidence else '評価条件は未確認です。',
            'machine_state':{'owner_hf_release':evidence, **observed}, 'next_allowed_actions':[],
            'blocking_reason':None if evidence else 'HF_RELEASE_UNVERIFIED'}


def _owner_hf_coverage_status(owner):
    """Report configuration from the private journal, without opening a slot."""
    try:
        from owner_hf_capacity import coverage_status
        build = os.environ.get('GPU_CONTROL_BUILD_COMMIT','')
        return {'build':build, 'state':coverage_status(submission_store,owner,build,int(time.time()))}
    except Exception:
        return {'state':'unknown'}


@api.post("/internal/sites/v1/tools/{tool}")
async def invoke(tool: str, request: Request):
    content_length = request.headers.get("content-length")
    limit = MAX_TRAINING_BODY_BYTES if tool in {'training_submit','training_status'} else MAX_BODY_BYTES
    if content_length is not None and (not content_length.isdigit() or int(content_length) > limit):
        return _error("request_too_large", 413)
    raw = await request.body()
    try:
        owner, verified_tool, arguments = _verify(
            raw, request.headers.get("x-gpu-control-sites-signature"), tool)
        if verified_tool == "runpod_queue_request":
            result = _runpod_relay(owner, arguments)
        elif verified_tool == "experiment_capabilities" and arguments:
            if "owner_hf_release" in arguments:
                if set(arguments) != {'owner_hf_release'}:
                    raise ValueError('invalid_hf_release')
                result = await asyncio.to_thread(_owner_hf_release_check,owner,arguments['owner_hf_release'])
            elif "owner_hf_readiness" in arguments:
                result = await asyncio.to_thread(_dispatch_owner_hf_readiness, arguments)
            else:
                result = await asyncio.to_thread(_dispatch_owner_kaggle_readiness, arguments)
        elif verified_tool in {"training_submit", "training_status", "training_cancel", "training_checkpoint", "training_artifact"}:
            if "/root/site-modal" not in sys.path:
                sys.path.insert(0, "/root/site-modal")
            approved_plan = arguments.get('approved_plan')
            if 'owner_hf_evaluation_request' in arguments:
                if verified_tool != 'training_submit':
                    raise ValueError('invalid_hf_dispatch')
                from owner_hf_dispatch import dispatch
                result = await asyncio.to_thread(dispatch, submission_store, owner, arguments)
            elif 'owner_hf_result_request' in arguments:
                if verified_tool != 'training_status':
                    raise ValueError('invalid_hf_receipt_request')
                from owner_hf_recovery import recover_receipt
                from owner_hf_dispatch import cleanup_evidence, recover_unsent
                result = await asyncio.to_thread(recover_receipt, submission_store, owner, arguments)
                result = await asyncio.to_thread(recover_unsent, submission_store, owner, arguments, result)
                result = {**result, **await asyncio.to_thread(cleanup_evidence, submission_store, result)}
            elif (verified_tool == 'training_status' and 'kaggle_sandbox_receipt' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_sandbox_status, owner, arguments)
            elif (verified_tool == 'training_status' and 'kaggle_export_inspect' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_export_inspect, owner, arguments)
            elif (verified_tool == 'training_status' and 'kaggle_export_reconcile' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_export_reconcile, owner, arguments)
            elif (verified_tool == 'training_status' and 'kaggle_kernel_readiness' in arguments):
                if (set(arguments) != {'run_id', 'plan_fingerprint', 'approved_plan', 'kaggle_kernel_readiness'} or
                        arguments['kaggle_kernel_readiness'] != {}):
                    raise ValueError('invalid_kernel_readiness')
                from owner_kaggle_stage_lifecycle import _validate_identity
                _validate_identity(owner, arguments['run_id'], arguments['plan_fingerprint'], approved_plan, KAGGLE_ACCOUNT)
                result = {'ready': _owner_kaggle_kernel_worker_ready()}
            elif (verified_tool == 'training_submit' and 'kaggle_kernel_send_ticket' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_kernel_ticket, owner, arguments)
            elif (verified_tool == 'training_submit' and 'kaggle_dataset_send_ticket' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_dataset_ticket, owner, arguments)
            elif (verified_tool == 'training_submit' and 'kaggle_verify_ticket' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_verify_ticket, owner, arguments)
            elif (verified_tool == 'training_submit' and 'kaggle_export_start' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_export_start, owner, arguments)
            elif (verified_tool == 'training_status' and 'kaggle_verify_receipt' in arguments):
                result = await asyncio.to_thread(_inspect_owner_kaggle_verify_sandbox, owner, arguments)
            elif (verified_tool == 'training_status' and isinstance(approved_plan, dict) and
                    approved_plan.get('provider') == 'kaggle' and 'kaggle_dataset_receipt' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_dataset_recovery, owner, arguments)
            elif (verified_tool == 'training_status' and isinstance(approved_plan, dict) and
                    approved_plan.get('provider') == 'kaggle' and 'kaggle_status_receipt' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_status, owner, arguments)
            elif (verified_tool == 'training_status' and isinstance(approved_plan, dict) and
                    approved_plan.get('provider') == 'kaggle' and 'kaggle_output_receipt' in arguments):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_output, owner, arguments)
            elif (verified_tool in {'training_checkpoint', 'training_artifact'} and
                    isinstance(approved_plan, dict) and approved_plan.get('provider') == 'kaggle'):
                result = await asyncio.to_thread(_dispatch_owner_kaggle_chunk, owner, verified_tool, arguments)
            else:
                custom_run_id = arguments.get("run_id")
                existing_custom = (submission_store.get(f"custom-training:{custom_run_id}")
                                   if isinstance(custom_run_id, str) else None)
                if uses_custom_training_lane(verified_tool, arguments, existing_custom):
                    if verified_tool in {"training_checkpoint", "training_artifact"}:
                        result = await asyncio.to_thread(_dispatch_custom_training, owner, verified_tool, arguments,
                                                         holder_id=None)
                    else:
                        # Web request IDs do not support FunctionCall.get recovery.
                        result = await asyncio.to_thread(_call_custom_training_worker, owner, verified_tool, arguments)
                    proof = result.pop("cancelled_stage_proof", None)
                    if proof is not None:
                        if (verified_tool != "training_cancel" or not isinstance(proof, dict) or
                                proof.get("owner") != owner or proof.get("run_id") != arguments.get("run_id") or
                                proof.get("plan_fingerprint") != arguments.get("plan_fingerprint")):
                            raise ValueError("invalid_cancelled_stage_proof")
                        result["cancelled_stage_attestation"] = _sign_cancelled_stage_attestation(proof)
                else:
                    if verified_tool == "training_artifact":
                        raise ValueError("artifact_not_available_for_registered_workload")
                    from map_training_backend import MapTrainingBackend, dispatch_training_tool
                    result = await asyncio.to_thread(
                        dispatch_training_tool, submission_store, MapTrainingBackend(), owner, verified_tool, arguments,
                        admission_enabled=os.environ.get("MAP_TRAINING_ADMISSION_ENABLED") == "true",
                    )
        elif verified_tool == "experiment_submit":
            result = _async_submit(owner, arguments)
        elif verified_tool in {"experiment_status", "experiment_result", "experiment_cancel"}:
            result = _async_observe(owner, verified_tool, arguments)
            if result is None:
                result = _service().invoke(owner, verified_tool, arguments)
        else:
            result = _service().invoke(owner, verified_tool, arguments)
            if verified_tool == 'experiment_capabilities' and result.get('status') == 'ok':
                result['machine_state']['owner_hf_coverage'] = await asyncio.to_thread(_owner_hf_coverage_status,owner)
                # The signed request terminates here. Sites only publishes a comparison.
                stage_image = os.environ.get('MODAL_IMAGE_ID', '')
                if re.fullmatch(r'im-[A-Za-z0-9]{8,128}', stage_image):
                    result['machine_state']['owner_stage_sha256'] = hashlib.sha256(stage_image.encode()).hexdigest()
        response_limit = MAX_BODY_BYTES
        if (verified_tool in {'training_checkpoint', 'training_artifact'} and
                isinstance(arguments, dict) and arguments.get('kaggle_page') is True and
                isinstance(arguments.get('approved_plan'), dict) and
                arguments['approved_plan'].get('provider') == 'kaggle' and
                os.environ.get('OWNER_KAGGLE_PAGE_READ_ENABLED') == 'true'):
            from owner_kaggle_chunk_readback import PAGE_BYTES
            response_limit = 4 * ((PAGE_BYTES + 2) // 3) + 8192
        if len(canonical_json_bytes(result)) > response_limit:
            return _error("response_too_large", 502)
        if not verified_tool.startswith("training_"):
            data_volume.commit()
        return result
    except PermissionError:
        return _error("invalid_delegation", 401)
    except FileExistsError:
        return _error("delegation_replayed", 409)
    except ValueError:
        return _error("invalid_delegation", 400)
    except Exception as exc:
        from provider_adapter_core import AdapterError
        if isinstance(exc, AdapterError):
            return _error(exc.code, exc.status)
        if tool in {"training_submit", "training_status", "training_cancel", "training_checkpoint", "training_artifact"}:
            print(f"MAP adapter failure in {tool}: {type(exc).__module__}.{type(exc).__name__}")
        return _error("provider_operation_failed", 503)


def _existing_config(tag):
    # Modal hydrates dependencies by position when importing inside a container.
    # Mirror the extra binding without serializing its ID into runtime env.
    if not _preserve_main:
        if os.getenv('GPU_CONTROL_BOUND_CONFIG') == 'true' and not modal.is_local():
            return [modal.Secret.from_dict({})]
        return []
    return [modal.Secret._from_id(os.environ['GPU_CONTROL_REUSE_' + tag.upper()])]


def _training_environment(*, training_worker=False):
    if _preserve_main:
        overlay = {'OWNER_KAGGLE_SANDBOX_READBACK_ENABLED': 'true', 'GPU_CONTROL_BOUND_CONFIG': 'true'}
        if training_worker and 'GPU_CONTROL_REUSE_RUNPOD_STAGE' in os.environ:
            value = os.environ['GPU_CONTROL_REUSE_RUNPOD_STAGE']
            if value not in ('true', 'false'):
                raise ValueError('invalid_runpod_stage_selection')
            overlay['OWNER_RUNPOD_SOURCE_STAGE_ENABLED'] = value
        if os.environ.get('GPU_CONTROL_REUSE_REFRESH_QUOTE') == 'true':
            for key in ('OWNER_TRAINING_HOURLY_MICROUSD', 'OWNER_TRAINING_STAGING_HOURLY_MICROUSD',
                        'OWNER_TRAINING_QUOTE_EXPIRES_AT'):
                overlay[key] = os.environ[key]
        return overlay
    return {key: os.environ[key] for key in (
        "MAP_TRAINING_SOURCE_SHA", "MAP_TRAINING_MODAL_IMAGE_ID", "MAP_TRAINING_IMAGE_DIGEST",
        "MAP_TRAINING_RUNTIME_SECONDS", "MAP_TRAINING_HOURLY_MICROUSD",
        "MAP_TRAINING_QUOTE_EXPIRES_AT", "MAP_TRAINING_ADMISSION_ENABLED",
        "MAP_TRAINING_CONTROL_PLANE_SHA", "OWNER_TRAINING_RUNTIME_IMAGE_ID", "OWNER_TRAINING_RUNTIME_PYTHON_VERSION",
        "OWNER_TRAINING_HOURLY_MICROUSD", "OWNER_TRAINING_QUOTE_EXPIRES_AT",
        "OWNER_TRAINING_STAGING_HOURLY_MICROUSD",
        "OWNER_TRAINING_MAX_RUNTIME_SECONDS", "OWNER_TRAINING_MAX_COST_MICROUSD",
        "OWNER_TRAINING_MONTHLY_MICROUSD",
        "OWNER_TRAINING_ADMISSION_ENABLED", "OWNER_KAGGLE_ADMISSION_ENABLED", "OWNER_KAGGLE_ISOLATED_READBACK_ENABLED",
        "OWNER_KAGGLE_SANDBOX_READBACK_ENABLED",
        "OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED",
        "OWNER_KAGGLE_SENDER_RELEASE_ENABLED", "OWNER_KAGGLE_VERIFY_SENDER_ENABLED",
        "OWNER_KAGGLE_DATASET_SENDER_ENABLED", "OWNER_KAGGLE_KERNEL_SENDER_ENABLED",
        "OWNER_KAGGLE_PAGE_READ_ENABLED",
        "OWNER_KAGGLE_OUTPUT_READ_ENABLED",
        "OWNER_KAGGLE_EXPORT_SENDER_ENABLED", "OWNER_KAGGLE_EXPORT_HF_REPO",
        "OWNER_RUNPOD_SOURCE_STAGE_ENABLED", "OWNER_HF_QUOTA_READ_ENABLED", "OWNER_HF_EXPECTED_ACCOUNT",
        "OWNER_HF_SEPARATE_SECRET_ENABLED",
    ) if key in os.environ and (training_worker or key != "OWNER_RUNPOD_SOURCE_STAGE_ENABLED")}


@app.function(
    image=adapter_image, secrets=[adapter_auth_secret, *_existing_config('custom_training_worker')], env=_training_environment(training_worker=True),
    volumes={"/source-store": custom_source_volume, "/checkpoint-store": custom_checkpoint_volume},
    timeout=120, cpu=1, memory=1024, max_containers=4, retries=0,
)
def custom_training_worker(envelope: dict[str, str]) -> dict[str, Any]:
    return _run_custom_training_worker(envelope)


_owner_hf_api_secrets = ([modal.Secret.from_name('gpu-control-hf-owner-eval', required_keys=['HF_TOKEN'])]
                         if _preserve_main or os.environ.get('OWNER_HF_SEPARATE_SECRET_ENABLED') == 'true' else [])


@app.function(
    image=adapter_image, secrets=[provider_secret, adapter_auth_secret, *_owner_hf_api_secrets, *_existing_config('provider_adapter_api')],
    env=_training_environment(),
    volumes={"/data": data_volume, "/source-store": custom_source_volume,
             "/checkpoint-store": custom_checkpoint_volume},
    timeout=120, startup_timeout=120, scaledown_window=10,
    cpu=(1,4), memory=(1024,4096), max_containers=1,
)
@modal.asgi_app(requires_proxy_auth=True)
def provider_adapter_api():
    return api
