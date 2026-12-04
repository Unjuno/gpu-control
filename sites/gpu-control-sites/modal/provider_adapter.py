"""Authenticated Modal adapter for registered external and Modal GPU work.

This is infrastructure for the registered providers plus the fixed, reviewed
MAP-44M training lane. It has no API for arbitrary public provider operations,
commands, images, or credentials.
"""
from __future__ import annotations

import asyncio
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
from provider_catalog import PROVIDER_ROUTES
from modal_resource_identity import (
    OWNER_TRAINING_APP_NAME,
    OWNER_TRAINING_CHECKPOINT_VOLUME_NAME,
    OWNER_TRAINING_SOURCE_VOLUME_NAME,
    PROVIDER_ADAPTER_AUTH_SECRET_NAME,
    PROVIDER_ADAPTER_DATA_VOLUME_NAME,
    PROVIDER_ADAPTER_NONCE_STORE_NAME,
    PROVIDER_ADAPTER_SUBMISSION_STORE_NAME,
    PROVIDER_WORKER_SECRET_NAME,
)
from custom_training_plan import (
    owner_training_adapter_environment,
)
from custom_training_tool_args import uses_custom_training_lane
from map_training_configuration import map_training_adapter_environment
from provider_adapter_auth import MAX_BODY_BYTES, authenticate_delegation
from provider_adapter_core import adapter_exception_response
from workload_registry import WORKLOADS
from provider_adapter_submission import (
    ProviderSubmissionLifecycle,
    submission_owner_binding as _submission_binding,
)
from provider_adapter_http_errors import PROVIDER_ADAPTER_HTTP_ERROR_STATUSES


APP_NAME = OWNER_TRAINING_APP_NAME
SOURCE_SHA = WORKLOADS["kaggle_training"]["source_sha"]
ADAPTER_ENVIRONMENT = {
    **map_training_adapter_environment(os.environ),
    **owner_training_adapter_environment(os.environ),
}
RUNPOD_ENDPOINT_ID = PROVIDER_ROUTES["runpod_gpu"]["endpoint_id"]

REPOSITORY_ROOT = next(
    (parent for parent in Path(__file__).resolve().parents if (parent / "sites" / "gpu-control-sites" / "modal").is_dir()),
    Path("/root"),
)
MODAL_ROOT = REPOSITORY_ROOT / "sites" / "gpu-control-sites" / "modal"

app = modal.App(APP_NAME)
data_volume = modal.Volume.from_name(PROVIDER_ADAPTER_DATA_VOLUME_NAME, create_if_missing=True)
custom_source_volume = modal.Volume.from_name(OWNER_TRAINING_SOURCE_VOLUME_NAME, create_if_missing=True)
custom_checkpoint_volume = modal.Volume.from_name(OWNER_TRAINING_CHECKPOINT_VOLUME_NAME, create_if_missing=True)
nonce_store = modal.Dict.from_name(PROVIDER_ADAPTER_NONCE_STORE_NAME, create_if_missing=True)
submission_store = modal.Dict.from_name(PROVIDER_ADAPTER_SUBMISSION_STORE_NAME, create_if_missing=True)
provider_secret = modal.Secret.from_name(PROVIDER_WORKER_SECRET_NAME)
adapter_auth_secret = modal.Secret.from_name(PROVIDER_ADAPTER_AUTH_SECRET_NAME)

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
    .add_local_dir(str(MODAL_ROOT), remote_path="/root/site-modal", copy=True)
    .env({"PYTHONPATH": "/root/provider-runtime:/root/site-modal"})
)

api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

def _error(code: str, status: int) -> JSONResponse:
    if status not in PROVIDER_ADAPTER_HTTP_ERROR_STATUSES.get(code, ()):
        code, status = "provider_operation_failed", 503
    return JSONResponse({"code": code}, status_code=status)


def _verify(raw: bytes, signature: str | None, expected_tool: str) -> tuple[str, str, dict[str, Any]]:
    return authenticate_delegation(raw, signature, expected_tool, nonce_store)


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
    from map_training_configuration import map_training_control_plane_sha

    kaggle_token = os.environ.get("KAGGLE_API_TOKEN", "")
    hf_write = os.environ.get("HF_ARTIFACT_WRITE_TOKEN", "")
    hf_read = os.environ.get("HF_SPACE_READ_TOKEN", "")
    settings = ProviderSettings(
        enable_kaggle=bool(kaggle_token), kaggle_api_token=kaggle_token,
        kaggle_username="UnjunoOrg", kaggle_staging_root="/data/kaggle-stage",
        kaggle_source_cache_root="/opt/orbitune-cache",
        enable_huggingface_space=bool(hf_read), hf_space_read_token=hf_read,
        hf_artifact_write_token=hf_write,
        hf_artifact_repositories=(WORKLOADS["huggingface_evaluation"]["artifact_repository"],),
        hf_space_allowlist=(WORKLOADS["huggingface_evaluation"]["adapter_manifest"]["provider_resource_id"],),
        max_output_bytes=65536,
    )
    settings.validate()
    artifact_store = HuggingFaceArtifactStore(settings) if hf_write else None
    kaggle = KaggleBackend(settings, artifact_store=artifact_store) if kaggle_token else None
    huggingface = HuggingFaceSpaceBackend(settings, require_zero_gpu_completion=True) if hf_read else None
    owner_training_config = owner_training_profile_settings(
        os.environ, control_plane_sha=map_training_control_plane_sha(os.environ))
    owner_training = owner_training_profile_status(owner_training_config,
        admission_enabled=owner_training_admission_enabled(os.environ))
    return ProviderAdapter(kaggle, huggingface,
                           ModalGpuBackend(submission_store=submission_store),
                           artifact_store=artifact_store, owner_training=owner_training)


def _custom_training_backend():
    """Build the owner-selected lane only from control-plane-pinned runtime config."""
    from custom_training_plan import owner_training_profile_settings
    from map_training_configuration import map_training_control_plane_sha

    profile = owner_training_profile_settings(
        os.environ, control_plane_sha=map_training_control_plane_sha(os.environ))
    image_id = profile["image_id"]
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
        commit_source=custom_source_volume.commit,
        commit_output=custom_checkpoint_volume.commit, reload_output=custom_checkpoint_volume.reload,
        checkpoint_root="/checkpoint-store",
    )


def _dispatch_custom_training(owner, tool, arguments):
    from custom_training_lifecycle import dispatch
    from custom_training_plan import (owner_training_admission_enabled,
                                      owner_training_profile_settings, validate_custom_plan)
    from map_training_configuration import map_training_control_plane_sha

    run_id = arguments.get("run_id")
    record = submission_store.get(f"custom-training:{run_id}") if isinstance(run_id, str) else None
    plan = (arguments.get("plan") if tool == "training_submit" else
            record.get("plan") if isinstance(record, dict) else arguments.get("approved_plan"))
    if not isinstance(plan, dict):
        raise ValueError("custom_training_plan_missing")

    def validate(plan_owner, fingerprint, candidate):
        profile = owner_training_profile_settings(
            os.environ, control_plane_sha=map_training_control_plane_sha(os.environ))
        if candidate.get("execution_kind") != "owner_selected_python":
            raise ValueError("custom_training_execution_kind_invalid")
        validate_custom_plan(candidate, image_id=profile["image_id"],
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
                    custom_args, validate=validate, admission_enabled=admission)


@app.function(
    image=adapter_image, secrets=[provider_secret, adapter_auth_secret],
    volumes={"/data": data_volume}, timeout=120, cpu=1, memory=1024,
    max_containers=1,
)
def provider_submit_worker(owner: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Run slow provider submission outside the bounded Sites HTTP request."""
    return submission_lifecycle.execute_worker(owner, arguments)


submission_lifecycle = ProviderSubmissionLifecycle(
    submission_store, _service, provider_submit_worker, data_volume,
)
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


@api.post("/internal/sites/v1/tools/{tool}")
async def invoke(tool: str, request: Request):
    content_length = request.headers.get("content-length")
    if content_length is not None and (not content_length.isdigit() or int(content_length) > MAX_BODY_BYTES):
        return _error("request_too_large", 413)
    raw = await request.body()
    verified_tool = None
    try:
        owner, verified_tool, arguments = _verify(
            raw, request.headers.get("x-gpu-control-sites-signature"), tool)
        if verified_tool == "runpod_queue_request":
            result = _runpod_relay(owner, arguments)
        elif verified_tool in {"training_submit", "training_status", "training_cancel", "training_checkpoint", "training_artifact"}:
            if "/root/site-modal" not in sys.path:
                sys.path.insert(0, "/root/site-modal")
            custom_run_id = arguments.get("run_id")
            existing_custom = (submission_store.get(f"custom-training:{custom_run_id}")
                               if isinstance(custom_run_id, str) else None)
            if uses_custom_training_lane(verified_tool, arguments, existing_custom):
                # The adapter is single-container and this synchronous lane
                # serializes status/cancel around the staging-to-GPU handoff.
                result = _dispatch_custom_training(owner, verified_tool, arguments)
            else:
                if verified_tool == "training_artifact":
                    raise ValueError("artifact_not_available_for_registered_workload")
                from map_training_backend import MapTrainingBackend, dispatch_training_tool
                from map_training_configuration import map_training_admission_enabled
                result = await asyncio.to_thread(
                    dispatch_training_tool, submission_store, MapTrainingBackend(), owner, verified_tool, arguments,
                    admission_enabled=map_training_admission_enabled(),
                )
        elif verified_tool == "experiment_submit":
            result = submission_lifecycle.submit(owner, arguments)
        elif verified_tool in {"experiment_status", "experiment_result", "experiment_cancel"}:
            result = submission_lifecycle.observe(owner, verified_tool, arguments)
            if result is None:
                result = _service().invoke(owner, verified_tool, arguments)
        else:
            result = _service().invoke(owner, verified_tool, arguments)
        if len(canonical_json_bytes(result)) > MAX_BODY_BYTES:
            return _error("response_too_large", 502)
        if not verified_tool.startswith("training_"):
            data_volume.commit()
        return result
    except Exception as exc:
        # Built-in exceptions only describe an invalid/replayed delegation
        # while the signed envelope is being verified. Provider code may raise
        # the same types and must not be reported as an authentication failure.
        code, status = adapter_exception_response(exc, verified_tool)
        if verified_tool is not None:
            safe_code = (code if status in PROVIDER_ADAPTER_HTTP_ERROR_STATUSES.get(code, ())
                         else "provider_operation_failed")
            print(json.dumps({"event": "provider_adapter_operation_failed", "tool": verified_tool,
                              "code": safe_code,
                              "exception_type": f"{type(exc).__module__}.{type(exc).__name__}"[:128]}))
        return _error(code, status)


@app.function(
    image=adapter_image, secrets=[provider_secret, adapter_auth_secret],
    env=ADAPTER_ENVIRONMENT,
    volumes={"/data": data_volume, "/source-store": custom_source_volume,
             "/checkpoint-store": custom_checkpoint_volume}, timeout=120, cpu=1, memory=1024,
    max_containers=1,
)
@modal.asgi_app(requires_proxy_auth=True)
def provider_adapter_api():
    return api
