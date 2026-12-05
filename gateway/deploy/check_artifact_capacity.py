"""Emit a journal-visible capacity status for a dedicated artifact filesystem."""
from __future__ import annotations

import json
import os
from pathlib import Path

from gpu_gateway.artifact_capacity_config import ArtifactCapacitySettings
from gpu_gateway.artifact_filesystem import available_bytes, dedicated_filesystem_issue


def inspect_capacity(root: str, minimum_free_bytes: int) -> dict:
    if type(minimum_free_bytes) is not int or minimum_free_bytes <= 0:
        return {"available": False, "reason": "invalid_minimum_free_bytes"}
    if not isinstance(root, str) or not root or not Path(root).is_absolute():
        return {"available": False, "reason": "invalid_artifact_path"}
    path = Path(root)
    issue = dedicated_filesystem_issue(path)
    if issue is not None:
        return {"available": False,
                "reason": "probe_failed" if issue == "probe_failed" else issue}
    try:
        free_bytes = available_bytes(path)
        return {"available": free_bytes >= minimum_free_bytes,
                "reason": None if free_bytes >= minimum_free_bytes else "below_minimum_free_bytes",
                "free_bytes": free_bytes,
                "minimum_free_bytes": minimum_free_bytes}
    except OSError:
        return {"available": False, "reason": "probe_failed"}


def main() -> int:
    try:
        settings = ArtifactCapacitySettings.from_environment(os.environ)
        result = inspect_capacity(settings.artifact_dir, settings.minimum_free_bytes)
    except ValueError:
        result = inspect_capacity("", 0)
    # Emit a stable state on every timer run so a journal/metrics bridge can
    # both raise and clear an alert. Delivery still belongs to the host sink.
    print(json.dumps({"check": "gpu-control-artifact-capacity",
                      "status": "ok" if result["available"] else "alert",
                      **result},
                     sort_keys=True, separators=(",", ":")), flush=True)
    return 0 if result["available"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
