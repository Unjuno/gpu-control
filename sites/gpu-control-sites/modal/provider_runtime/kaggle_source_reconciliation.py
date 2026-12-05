"""Verify an ambiguous Kaggle submission against its exact staged source."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any, Callable, Mapping


def verify_kaggle_provider_source(
    prepared: Mapping[str, Any], version: int, *, command: Callable[..., Any],
) -> None:
    """Pull one candidate version and prove its code and execution policy match."""
    stage = Path(str(prepared["stage"])).resolve()
    with tempfile.TemporaryDirectory(prefix=".provider-source-", dir=stage) as directory:
        temporary = Path(directory)
        reference = f'{prepared["kernel"]}/{version}'
        pulled = command("kernels", "pull", reference, "-p", str(temporary), "-m")
        if pulled.returncode != 0:
            raise RuntimeError("Kaggle reconciliation source download failed")
        if any(item.is_symlink() for item in temporary.rglob("*")):
            raise RuntimeError("Kaggle reconciliation source contains a symlink")

        remote_script = temporary / "train.py"
        local_script = stage / "train.py"
        if (not remote_script.is_file() or remote_script.is_symlink() or
                hashlib.sha256(remote_script.read_bytes()).digest() !=
                hashlib.sha256(local_script.read_bytes()).digest()):
            raise RuntimeError("Kaggle reconciliation source does not match the staged bundle")
        try:
            remote_metadata = json.loads(
                (temporary / "kernel-metadata.json").read_text(encoding="utf-8"))
            local_metadata = json.loads(
                (stage / "kernel-metadata.json").read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Kaggle reconciliation metadata is unavailable") from exc
        if (_metadata_projection(remote_metadata) !=
                _metadata_projection(local_metadata)):
            raise RuntimeError("Kaggle reconciliation metadata does not match")


def _metadata_projection(metadata: object) -> dict[str, object]:
    """Normalize documented Kaggle metadata while comparing security controls."""
    if not isinstance(metadata, Mapping):
        raise RuntimeError("Kaggle reconciliation metadata is invalid")

    def boolean(name: str) -> bool:
        value = metadata.get(name)
        if type(value) is bool:
            return value
        if isinstance(value, str) and value.lower() in {"true", "false"}:
            return value.lower() == "true"
        raise RuntimeError("Kaggle reconciliation metadata boolean is invalid")

    projection: dict[str, object] = {}
    for name in ("id", "title", "code_file", "language", "kernel_type", "machine_shape"):
        value = metadata.get(name)
        if not isinstance(value, str) or not value:
            raise RuntimeError("Kaggle reconciliation metadata identity is invalid")
        projection[name] = value
    for name in ("is_private", "enable_gpu", "enable_tpu", "enable_internet"):
        projection[name] = boolean(name)
    docker_image = metadata.get("docker_image")
    if docker_image not in (None, ""):
        raise RuntimeError("Kaggle reconciliation custom image is not allowed")
    projection["docker_image"] = ""
    for name in ("dataset_sources", "competition_sources", "kernel_sources", "model_sources"):
        value = metadata.get(name)
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            raise RuntimeError("Kaggle reconciliation metadata sources are invalid")
        projection[name] = value
    return projection
