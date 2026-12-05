"""Turn an owner-registered Kaggle workload into a verified private Kernel stage."""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any, Mapping

from .git_commit import is_git_commit_sha
from .settings import ProviderSettings


_KERNEL_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_-]{0,49})/([a-z0-9][a-z0-9-]{0,49})$")
_RUN_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_FREE_GPU_ACCELERATORS = frozenset({"NvidiaTeslaT4", "NvidiaL4", "NvidiaL4X1"})


class KaggleKernelStaging:
    """Own registered manifest checks and the exact private Kernel upload tree."""

    def __init__(self, settings: ProviderSettings) -> None:
        self.settings = settings

    def manifest(self, run: Mapping[str, Any]) -> tuple[str, str, str, str]:
        try:
            manifest = (run["plan"].get("workload_manifest") or
                        run["registered_workload_manifest"])
            kernel = manifest["provider_resource_id"]
            source_sha = manifest["source_sha"]
            accelerator = manifest["gpu"]
        except (KeyError, TypeError) as exc:
            raise ValueError("Kaggle plan is missing its registered manifest") from exc
        match = _KERNEL_RE.fullmatch(kernel) if isinstance(kernel, str) else None
        if manifest.get("provider") != "kaggle" or match is None:
            raise ValueError("Kaggle workload requires a canonical owner/kernel slug")
        owner, slug = match.groups()
        if owner.lower() != self.settings.kaggle_username.lower():
            raise ValueError("Kaggle kernel must be owned by the configured account")
        if not is_git_commit_sha(source_sha):
            raise ValueError("Kaggle workload requires a full source SHA")
        if accelerator not in _FREE_GPU_ACCELERATORS:
            raise ValueError("Kaggle accelerator is not in the reviewed free-GPU allowlist")
        return owner, slug, source_sha, accelerator

    def _stage(self, run: Mapping[str, Any]) -> Path:
        run_id = run.get("id")
        if not isinstance(run_id, str) or _RUN_ID_RE.fullmatch(run_id) is None:
            raise ValueError("Kaggle run id is invalid")
        root = Path(self.settings.kaggle_staging_root).resolve()
        stage = (root / run_id).resolve()
        if stage.parent != root:
            raise ValueError("trusted Kaggle staging directory is unavailable")
        if not stage.exists() and self.settings.kaggle_source_cache_root:
            from .orbitune_workload import stage_orbitune_checkout
            _owner, _slug, source_sha, _accelerator = self.manifest(run)
            checkout = Path(self.settings.kaggle_source_cache_root).resolve() / source_sha
            stage_orbitune_checkout(checkout, stage, expected_sha=source_sha)
        if not stage.is_dir():
            raise ValueError("trusted Kaggle staging directory is unavailable")
        return stage

    def prepare(self, run: Mapping[str, Any]) -> dict[str, object]:
        """Verify trusted bytes and write the only permitted Kernel metadata."""
        owner, slug, source_sha, accelerator = self.manifest(run)
        stage = self._stage(run)
        try:
            provenance = json.loads(
                (stage / "gpu-control-provenance.json").read_text(encoding="utf-8"))
            manifest = (run["plan"].get("workload_manifest") or
                        run["registered_workload_manifest"])
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ValueError("Kaggle trusted stage provenance is unavailable") from exc
        from .orbitune_workload import staged_bundle_digest
        if (not isinstance(provenance, Mapping) or
                provenance.get("source_sha") != source_sha or
                provenance.get("image_digest") != manifest.get("image_digest") or
                provenance.get("image_digest") != staged_bundle_digest(stage)):
            raise ValueError("Kaggle staged bundle does not match the registered image digest")
        metadata = {
            "id": f"{owner}/{slug}",
            "title": slug,
            "code_file": "train.py",
            "language": "python",
            "kernel_type": "script",
            "is_private": True,
            "enable_gpu": True,
            "enable_tpu": False,
            "enable_internet": False,
            "docker_image": "",
            "machine_shape": accelerator,
            "dataset_sources": [],
            "competition_sources": [],
            "kernel_sources": [],
            "model_sources": [],
        }
        (stage / "kernel-metadata.json").write_text(
            json.dumps(metadata, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        return {
            "kernel": f"{owner}/{slug}", "source_sha": source_sha,
            "accelerator": accelerator, "stage": str(stage),
        }
