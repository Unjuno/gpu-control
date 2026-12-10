"""Modal transport for the private, fixed MAP training function."""
import os
import re
import time
import hashlib

import modal

from map_training_configuration import map_training_profile_settings
from map_training_job import validate_map_plan


APP_NAME = "gpu-control-map-training"
FUNCTION_NAME = "train_map"
CALL_ID = re.compile(r"^fc-[A-Za-z0-9]{8,128}$")

# These four terminal records predate cleanup receipts. This reviewed cohort is
# intentionally finite; no later run can qualify for this recovery path.
LEGACY_RUN_BINDINGS = {
    "883d04c4476407d3805398401e275e010eaf23e8d15b6fc2f26eb7269cf13473": ("95440cc402327e2de5d50ca8cd56665282d5a09fd5e8fbb50fc17f5f259cb677", "failed", "TRAINING_PROVIDER_FAILURE"),
    "af018bf7bcb17369281b5631d2c1e4c56af386e0b8d52a8f608716cbf1e0bc0b": ("87e47b9a2fe2d4eae4be4491f2bf25780b6cc454d90462fc2a61db8bf851c741", "failed", "TRAINING_RUNTIME_LIMIT"),
    "feaf8210d0481591d475881e330d1255f3dbbed98131bb120d42957b9e4cd903": ("98a0b53583b2f3021055b2989fbe2908c7dc8ae64ab1dc882e58d3aa34b28503", "succeeded", None),
    "4362be406a4d63ada33a79acdbc2b84f1c23d4d3250aad8c301fa4c262455805": ("23ac7620e0abdda6c059b6ae1a0602514c1db8e4dbd0cc99a0db166bda35275d", "succeeded", None),
}
LEGACY_APP_ID = "ap-51xbjlrZ5sK3IcfLp2kGVl"
LEGACY_FUNCTION_ID = "fu-8YPXrdr9QSf7UBK4859fxd"


def _legacy_containers_empty():
    # The Modal CLI's TaskList implementation uses this same pinned-SDK RPC.
    # Run it through the current container's Modal client; a fresh CLI
    # subprocess cannot reliably inherit the in-container client session.
    from modal.client import _Client
    from modal._utils.async_utils import synchronizer
    from modal_proto import api_pb2

    async def list_containers():
        client = await _Client.from_env()
        response = await client._stub.TaskList(
            api_pb2.TaskListRequest(environment_name="main", app_id=LEGACY_APP_ID),
            timeout=8, retry=None,
        )
        return not response.tasks

    return synchronizer.create_blocking(list_containers)()


def legacy_cleanup_evidence(backend, run_id, fingerprint, record, admission_enabled,
                            containers_empty=_legacy_containers_empty):
    """Read-only evidence for reviewed legacy calls, never a general cleanup override."""
    binding = hashlib.sha256(f"{run_id}:{fingerprint}".encode()).hexdigest()
    plan, terminal = record.get("plan"), record.get("terminal_result")
    if admission_enabled or binding not in LEGACY_RUN_BINDINGS or not isinstance(plan, dict) or not isinstance(terminal, dict):
        return None
    expected = {"run_id": run_id, "repository": "unjuno/model-as-a-paper",
        "commit": "d32ae5ba1df27f2c93915b68e78ce67a60254c64",
        "image_digest": "im-5KQ7sh6bu1iVkkO3yxgitS", "gpu": "L4", "runtime_seconds": 120}
    if any(plan.get(k) != v for k, v in expected.items()) or record.get("state") != terminal.get("state"):
        return None
    if terminal.get("state") == "succeeded":
        if terminal.get("gpu_used") is not True or not isinstance(terminal.get("checkpoint"), dict):
            return None
    elif terminal.get("state") != "failed" or terminal.get("failure_code") not in {
        "TRAINING_PROVIDER_FAILURE", "TRAINING_RUNTIME_LIMIT"}:
        return None
    stage = "call"
    try:
        call_id = _required_call_id(record.get("call_id"))
        call_hash = hashlib.sha256(call_id.encode()).hexdigest()
        if (call_hash, terminal.get("state"), terminal.get("failure_code")) != LEGACY_RUN_BINDINGS[binding]:
            return None
        try:
            backend._call_lookup(call_id).get(timeout=0)
        except modal.exception.NotFoundError:
            pass
        else:
            return None
        stage = "function_stats"
        function = backend._function_lookup()
        stats = function.get_current_stats()
        if function.object_id != LEGACY_FUNCTION_ID:
            return None
        if any(getattr(stats, name, None) != 0 for name in ("backlog", "num_total_runners", "num_running_inputs")):
            return None
        stage = "container_list"
        if not containers_empty():
            print("legacy_cleanup_observation_unavailable stage=container_list result=not_empty")
            return None
    except Exception as exc:
        # Stage and exception class only: no tokens, handles, or provider output.
        print(f"legacy_cleanup_observation_unavailable stage={stage} error={type(exc).__name__}")
        return None
    return {"kind": "legacy_map_terminal_idle_v1", "observed_at": int(time.time()),
        "app_id": LEGACY_APP_ID, "function_id": LEGACY_FUNCTION_ID,
        "call_id_sha256": call_hash,
        "backlog": 0, "runners": 0, "running_inputs": 0, "app_containers": 0,
        "historical_versions": "unavailable"}


def _required_call_id(value):
    if not isinstance(value, str) or CALL_ID.fullmatch(value) is None:
        raise ValueError("training_call_id_invalid")
    return value


def _validate_training_authorization(value, owner, run_id, fingerprint, plan):
    """Require the exact one-use owner confirmation at the Sites boundary."""
    now = int(time.time())
    control_plane_sha = os.environ.get("MAP_TRAINING_CONTROL_PLANE_SHA", "")
    required = {
        "authorization_id", "authorization_source", "authorization_reference", "decision_record_id",
        "authorized_by", "control_plane_sha", "target_repository", "target_sha", "image_digest",
        "provider", "provider_resource_id", "gpu_count", "runtime_seconds", "max_cost_microusd",
        "authorized_at", "expires_at", "owner", "run_id", "plan_fingerprint",
    }
    if (not isinstance(value, dict) or set(value) != required
            or value.get("authorization_source") not in {
                "site_owner_plan_confirmation", "chatgpt_mcp_write_confirmation"
            }
            or value.get("owner") != owner or value.get("authorized_by") != owner
            or value.get("run_id") != run_id or value.get("plan_fingerprint") != fingerprint
            or value.get("decision_record_id") != f"training-plan:{run_id}:{fingerprint}"
            or value.get("control_plane_sha") != control_plane_sha
            or re.fullmatch(r"[0-9a-f]{40}", control_plane_sha) is None
            or re.fullmatch(r"[0-9a-f]{32}", str(value.get("authorization_id", ""))) is None
            or re.fullmatch(r"[0-9a-f]{64}", str(value.get("authorization_reference", ""))) is None
            or value.get("target_repository") != plan.get("repository")
            or value.get("target_sha") != plan.get("commit")
            or value.get("image_digest") != plan.get("image_digest")
            or value.get("provider") != plan.get("provider")
            or value.get("provider_resource_id") != plan.get("provider_resource_id")
            or value.get("gpu_count") != plan.get("gpu_count")
            or value.get("runtime_seconds") != plan.get("runtime_seconds")
            or value.get("max_cost_microusd") != plan.get("max_cost_microusd")
            or type(value.get("authorized_at")) is not int
            or type(value.get("expires_at")) is not int
            or value["authorized_at"] > now or value["authorized_at"] < now - 600
            or not now < value["expires_at"] <= min(value["authorized_at"] + 600, now + 600)):
        raise ValueError("training_authorization_invalid")


class MapTrainingBackend:
    """Only the trusted adapter may supply plans and persisted call handles."""

    def __init__(self, function_lookup=None, call_lookup=None):
        self._function_lookup = function_lookup or (
            lambda: modal.Function.from_name(APP_NAME, FUNCTION_NAME, environment_name="main")
        )
        self._call_lookup = call_lookup or modal.FunctionCall.from_id

    def validate(self, plan):
        profile = map_training_profile_settings()
        validate_map_plan(
            plan, source_sha=profile["source_sha"], image_digest=profile["image_digest"],
            hourly_microusd=profile["hourly_microusd"], quote_expires_at=profile["quote_expires_at"],
        )
        if plan["runtime_seconds"] != profile["runtime_seconds"]:
            raise ValueError("training_runtime_mismatch")

    def start(self, plan):
        # Only a durable claim may reach spawn. Never retry ambiguous transport.
        self.validate(plan)
        call = self._function_lookup().spawn(plan)
        return _required_call_id(call.object_id)

    def inspect(self, call_id, plan):
        call = self._call_lookup(_required_call_id(call_id))
        try:
            result = call.get(timeout=0)
        except modal.exception.InputCancellation:
            return {"state": "cancelled", "cleanup_state": "confirmed"}
        except modal.exception.FunctionTimeoutError:
            return {"state": "failed", "failure_code": "TRAINING_RUNTIME_LIMIT",
                    "cleanup_state": "confirmed"}
        except modal.exception.RemoteError:
            return {"state": "failed", "failure_code": "TRAINING_PROVIDER_FAILURE",
                    "cleanup_state": "confirmed"}
        except (TimeoutError, modal.exception.TimeoutError) as exc:
            if type(exc) not in (TimeoutError, modal.exception.TimeoutError):
                raise
            return {"state": "running"}
        if result == {"run_id": plan.get("run_id"), "failure_code": "TRAINING_WORKLOAD_FAILURE"}:
            return {"state": "failed", "failure_code": "TRAINING_WORKLOAD_FAILURE",
                    "cleanup_state": "confirmed"}
        if (not isinstance(result, dict)
                or result.get("run_id") != plan["run_id"]
                or result.get("source_sha") != plan["commit"]
                or result.get("image_digest") != plan["image_digest"]
                or result.get("dataset") != plan["dataset"]
                or result.get("run_name") != plan["run_name"]
                or result.get("gpu_used") is not True
                or type(result.get("steps")) is not int or not 1 <= result["steps"] <= plan["steps"]):
            raise ValueError("training_result_identity_mismatch")
        checkpoint = result.get("checkpoint")
        if (not isinstance(checkpoint, dict)
                or not re.fullmatch(r"step-[0-9]{9}-[a-f0-9]{8}\.pt", str(checkpoint.get("filename", "")))
                or not re.fullmatch(r"[a-f0-9]{64}", str(checkpoint.get("sha256", "")))
                or type(checkpoint.get("size_bytes")) is not int
                or not 1 <= checkpoint["size_bytes"] <= 1024 ** 3):
            raise ValueError("training_checkpoint_manifest_invalid")
        return {"state": "succeeded", "cleanup_state": "confirmed",
                "steps": result["steps"], "gpu_used": True,
                "dataset": result["dataset"], "run_name": result["run_name"],
                "checkpoint": {key: checkpoint[key] for key in ("filename", "sha256", "size_bytes")}}

    def checkpoint_download(self, run_id, manifest):
        volume = modal.Volume.from_name("gpu-control-map-checkpoints", environment_name="main")
        return {
            "url": volume.get_dashboard_url(),
            "path": f"/{run_id}/{manifest['filename']}",
            "authentication": "modal_workspace",
        }

    def recover_checkpoint(self, run_id):
        reader = modal.Function.from_name(APP_NAME, "read_map_checkpoint", environment_name="main")
        return reader.remote(run_id, None, 0, 0)

    def checkpoint(self, run_id, manifest, offset, max_bytes):
        if (type(offset) is not int or not 0 <= offset < manifest["size_bytes"]
                or type(max_bytes) is not int or not 1 <= max_bytes <= 24576):
            raise ValueError("invalid_checkpoint_range")
        reader = modal.Function.from_name(APP_NAME, "read_map_checkpoint", environment_name="main")
        return reader.remote(run_id, manifest, offset, max_bytes)

    def cancel(self, call_id):
        self._call_lookup(_required_call_id(call_id)).cancel(terminate_containers=True)
        return {"state": "cancel_requested"}


def dispatch_training_tool(store, backend, owner, tool, args, *, admission_enabled):
    """Bind every provider interaction to the signed owner and saved run."""
    run_id = args.get("run_id")
    fingerprint = args.get("plan_fingerprint")
    if (not isinstance(run_id, str) or re.fullmatch(r"[a-f0-9]{32}", run_id) is None
            or not isinstance(fingerprint, str) or re.fullmatch(r"[a-f0-9]{64}", fingerprint) is None):
        raise ValueError("training_run_identity_invalid")
    key = f"map-training:{run_id}"
    binding = {"owner": owner, "fingerprint": fingerprint}
    record = store.get(key)
    if record is not None and any(record.get(k) != v for k, v in binding.items()):
        raise ValueError("training_run_identity_mismatch")

    if tool == "training_submit" and record is None:
        if not admission_enabled:
            return {"state": "blocked", "reason": "TRAINING_ADMISSION_DISABLED"}
        plan = args.get("plan")
        if not isinstance(plan, dict) or plan.get("run_id") != run_id:
            raise ValueError("training_plan_invalid")
        backend.validate(plan)
        authorization = args.get("authorization")
        deadline = args.get("authorization_expires_at")
        if (not isinstance(authorization, dict) or type(deadline) is not int
                or deadline != authorization.get("expires_at") or deadline <= int(time.time())):
            return {"state": "blocked", "reason": "TRAINING_AUTHORIZATION_EXPIRED"}
        _validate_training_authorization(authorization, owner, run_id, fingerprint, plan)
        claim = {**binding, "plan": plan, "state": "dispatching"}
        if store.put(key, claim, skip_if_exists=True):
            call_id = backend.start(plan)
            store.put(key, {**claim, "call_id": call_id, "state": "running"})
            return {"state": "running"}
        record = store.get(key)
        if not isinstance(record, dict) or any(record.get(k) != v for k, v in binding.items()):
            raise ValueError("training_run_identity_mismatch")

    if record is None:
        return {"state": "not_found"}
    if tool == "training_submit":
        return {"state": record["state"]}
    if "call_id" not in record:
        return {"state": "uncertain"}
    terminal = record.get("terminal_result")
    if tool == "training_cancel" and terminal is None:
        if record["state"] == "cancel_requested":
            return {"state": "cancel_requested"}
        response = backend.cancel(record["call_id"])
        store.put(key, {**record, "state": "cancel_requested"})
        return response
    if tool not in {"training_cancel", "training_status", "training_checkpoint"}:
        raise ValueError("training_tool_invalid")
    if terminal is None:
        result = backend.inspect(record["call_id"], record["plan"])
        if result["state"] in {"succeeded", "cancelled", "failed"}:
            terminal = result
            store.put(key, {**record, "state": result["state"], "terminal_result": result})
    else:
        result = terminal
    if (tool == "training_status" and result.get("cleanup_state") is None
            and isinstance(backend, MapTrainingBackend)):
        evidence = legacy_cleanup_evidence(backend, run_id, fingerprint, record, admission_enabled)
        if evidence:
            result = {**result, "cleanup_state": "confirmed", "legacy_cleanup_evidence": evidence}
    if result["state"] == "running" and record["state"] == "cancel_requested":
        result = {"state": "cancel_requested"}
    if tool == "training_checkpoint":
        checkpoint = result.get("checkpoint")
        if not checkpoint and result.get("failure_code") == "TRAINING_RUNTIME_LIMIT":
            checkpoint = backend.recover_checkpoint(run_id)
            if checkpoint:
                recovered = {**result, "checkpoint": checkpoint}
                store.put(key, {**record, "state": result["state"], "terminal_result": recovered})
        if not checkpoint:
            return {"state": "checkpoint_not_ready"}
        return {"state": "succeeded", "checkpoint_chunk": backend.checkpoint(
            run_id, checkpoint, args.get("offset"), args.get("max_bytes"))}
    if tool == "training_status" and result.get("checkpoint"):
        return {**result, "checkpoint_download": backend.checkpoint_download(run_id, result["checkpoint"])}
    return result
