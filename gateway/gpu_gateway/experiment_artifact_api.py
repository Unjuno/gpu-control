"""Owner-scoped, cleanup-gated artifact reads for experiment tools."""
from __future__ import annotations

import base64

from .artifacts import ArtifactStore
from .errors import GatewayError
from .experiment_api_contracts import ArtifactInput, envelope as _envelope
from .run_state import RUN_CLEANUP_SETTLED_STATES, TERMINAL_RUN_STATES
from .scopes import EXPERIMENTS_READ
from .service import ExperimentService, Principal


def read_experiment_artifact(service: ExperimentService, principal: Principal, arguments: dict) -> dict:
    """Return a verified bounded artifact chunk after owner and cleanup checks."""
    request = ArtifactInput.model_validate(arguments)
    principal.require(EXPERIMENTS_READ)
    run = service.get(principal, request.run_id)
    if run["state"] not in TERMINAL_RUN_STATES:
        return _envelope(status="pending", summary="成果物は実験とcleanupが完了してから取得できます。",
                         machine_state={"run_id": request.run_id},
                         next_actions=["experiment_status"], blocker="ARTIFACT_NOT_READY")
    stored = service.store.read(request.run_id)
    if stored is None or stored["cleanup_state"] not in RUN_CLEANUP_SETTLED_STATES:
        raise GatewayError("artifact_unavailable", "Experiment cleanup is not confirmed", 409)
    result = run.get("result")
    manifests = result.get("artifacts", []) if isinstance(result, dict) else []
    manifest = next((item for item in manifests
                     if isinstance(item, dict) and item.get("artifact_id") == request.artifact_id), None)
    if manifest is None:
        raise GatewayError("not_found", "Artifact not found", 404)
    now = int(service.clock())
    expiry = manifest.get("expires_at")
    if type(expiry) is int and expiry <= now:
        raise GatewayError("artifact_expired", "Artifact retention period has expired", 410)
    try:
        chunk = ArtifactStore(service.settings.artifact_dir).get(
            principal.owner, request.run_id, request.artifact_id,
            offset=request.offset, length=request.length,
            expected_sha256=manifest["sha256"], expected_size=manifest["size_bytes"])
    except (OSError, ValueError, KeyError):
        raise GatewayError("artifact_unavailable", "Artifact is missing or failed integrity verification", 410) from None
    next_offset = request.offset + len(chunk)
    return _envelope(status="ok", summary="成果物の一部を取得しました。",
                     machine_state={"run_id": request.run_id, "artifact_id": request.artifact_id,
                                    "offset": request.offset, "next_offset": next_offset,
                                    "complete": next_offset >= manifest["size_bytes"],
                                    "sha256": manifest["sha256"], "size_bytes": manifest["size_bytes"],
                                    "media_type": manifest["media_type"],
                                    "data_base64": base64.b64encode(chunk).decode("ascii")},
                     next_actions=[])
