"""Kaggle output retrieval, validation, and artifact publication."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import zipfile
from typing import Any, Callable, Mapping

from .contracts import Observation
from .settings import ProviderSettings


class KaggleResultCapture:
    """Own the bounded output-to-result contract for one Kaggle run."""

    def __init__(
        self, settings: ProviderSettings, *, command: Callable[..., Any],
        inspect: Callable[[dict], Observation], artifact_store: Any = None,
    ) -> None:
        self.settings = settings
        self.command = command
        self.inspect = inspect
        self.artifact_store = artifact_store

    def capture(self, handle: dict) -> Observation:
        observation = self.inspect(handle)
        if observation.state != "succeeded":
            return observation
        ref = f'{handle["owner"]}/{handle["kernel_slug"]}/{handle["version"]}'
        stage_root = Path(self.settings.kaggle_staging_root).resolve()
        output_root = (stage_root / str(handle["run_id"]) / f'output-v{handle["version"]}').resolve()
        if output_root.parent.parent != stage_root:
            raise ValueError("Kaggle output directory escaped the trusted staging root")
        result_path = output_root / "gpu-control-output" / "result.json"
        if not result_path.is_file():
            output_root.mkdir(parents=True, exist_ok=True)
            downloaded = self.command(
                "kernels", "output", ref, "-p", str(output_root), "--force",
            )
            if downloaded.returncode != 0:
                raise RuntimeError("Kaggle output download failed")
        directory = output_root / "gpu-control-output"
        expected = {"result.json", "training-config.json", "evaluation.json", "checkpoint.pt"}
        if (not directory.is_dir() or any(item.is_symlink() for item in output_root.rglob("*")) or
                {item.name for item in directory.iterdir()} != expected or
                any(not item.is_file() for item in directory.iterdir())):
            raise RuntimeError("Kaggle output bundle is incomplete or unsafe")
        limits = {"result.json": 1_048_576, "training-config.json": 1_048_576,
                  "evaluation.json": 1_048_576, "checkpoint.pt": 64 * 1024 * 1024}
        if any((directory / name).stat().st_size < 1 or
               (directory / name).stat().st_size > limit for name, limit in limits.items()):
            raise RuntimeError("Kaggle output file exceeds its bound")
        try:
            raw = json.loads(result_path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Kaggle result manifest is invalid") from exc
        checkpoint = directory / "checkpoint.pt"
        checkpoint_sha = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
        evaluation = raw.get("evaluation") if isinstance(raw, Mapping) else None
        required = {
            "status": "succeeded", "source_sha": handle["source_sha"],
            "checkpoint_sha256": checkpoint_sha,
        }
        if (not isinstance(raw, Mapping) or any(raw.get(k) != v for k, v in required.items()) or
                not isinstance(evaluation, Mapping)):
            raise RuntimeError("Kaggle result does not match the registered workload")
        if (type(raw.get("exit_status")) is not int or raw["exit_status"] != 0 or
                type(raw.get("steps")) is not int or raw["steps"] != 100):
            raise RuntimeError("Kaggle result does not match the registered workload")
        numeric = (raw.get("elapsed_seconds"), raw.get("first_loss"), raw.get("final_loss"),
                   evaluation.get("validation_loss"))
        if any(not isinstance(value, (int, float)) or isinstance(value, bool) or
               not math.isfinite(value) for value in numeric):
            raise RuntimeError("Kaggle result metrics are invalid")
        if not isinstance(raw.get("gpu_name"), str) or not raw["gpu_name"].strip():
            raise RuntimeError("Kaggle result did not identify a GPU")
        elapsed = float(raw["elapsed_seconds"])
        external_artifacts = []
        if self.settings.hf_artifact_repositories:
            store = self.artifact_store
            if store is None:
                from .huggingface_artifacts import HuggingFaceArtifactStore
                store = HuggingFaceArtifactStore(self.settings)
            from .artifact_contract import PROVIDER_ARTIFACT_ID, provider_artifact_path
            bundle = output_root / PROVIDER_ARTIFACT_ID
            with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_STORED) as archive:
                for name in sorted(expected):
                    info = zipfile.ZipInfo(f"gpu-control-output/{name}", (1980, 1, 1, 0, 0, 0))
                    info.external_attr = 0o100600 << 16
                    archive.writestr(info, (directory / name).read_bytes())
            external_artifacts.append(store.publish(
                bundle, repo_id=self.settings.hf_artifact_repositories[0],
                path_in_repo=provider_artifact_path(handle["run_id"]),
                run_id=handle["run_id"], source_sha=handle["source_sha"],
            ))
        result = {
            "schema_version": 2, "run_id": handle["run_id"],
            "source_sha": handle["source_sha"],
            "plan_fingerprint": handle["plan_fingerprint"], "provider": "kaggle",
            "image_digest": handle["image_digest"], "simulation": False,
            "gpu_used": True, "device": raw["gpu_name"], "exit_code": 0,
            "started_at": handle["started_at"],
            "finished_at": handle["started_at"] + max(1, math.ceil(elapsed)),
            "runtime_seconds": elapsed,
            "metrics": {"steps": 100, "first_loss": float(raw["first_loss"]),
                        "final_loss": float(raw["final_loss"]),
                        "validation_loss": float(evaluation["validation_loss"])},
            "checks": ["kaggle_exact_version", "checkpoint_reloaded"],
            "checksum": checkpoint_sha, "artifacts": [],
            "external_artifacts": external_artifacts, "known_cost_usd": "0",
            "cost_classification": "FREE_QUOTA", "cleanup_state": "pending",
            "logs": observation.result.get("logs", ""),
            "logs_truncated": observation.result.get("logs_truncated", False),
        }
        return Observation("succeeded", result)

