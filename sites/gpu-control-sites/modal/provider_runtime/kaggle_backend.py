"""Fail-closed Kaggle Kernel execution through the official CLI.

Only operator-registered plans reach this module.  It never accepts arbitrary
CLI flags, never retries a push, and keeps a small non-secret reconciliation
journal beside the trusted staging directory before provider submission.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Mapping

from .contracts import (
    Observation, bounded_text, is_successful_candidate_observation, provider_run_identity,
)
from .kaggle_quota import remaining_gpu_seconds
from .kaggle_result_capture import KaggleResultCapture
from .kaggle_kernel_staging import KaggleKernelStaging
from .kaggle_source_reconciliation import verify_kaggle_provider_source
from .settings import ProviderSettings


_PROVIDER_STARTUP_GRACE_SECONDS = 15 * 60
KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS = frozenset({
    "PATH", "TMPDIR", "LANG", "LC_ALL", "TZ",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
    "http_proxy", "https_proxy", "no_proxy",
})


class KaggleQuotaError(RuntimeError):
    pass


@dataclass(frozen=True)
class KaggleCommandResult:
    returncode: int
    stdout: str
    stderr: str


def _default_runner(argv: tuple[str, ...]) -> KaggleCommandResult:
    # The worker can hold credentials for several providers.  The Kaggle CLI
    # needs only its own token and basic process/transport configuration; do
    # not inherit HF, Modal, RunPod, database, OAuth, or signing secrets.
    token = os.environ.get("KAGGLE_API_TOKEN", "")
    if not token or token != token.strip() or any(character.isspace() for character in token):
        raise RuntimeError("Kaggle worker token is not configured")
    environment = {
        key: value for key, value in os.environ.items()
        if key in KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS
    }
    environment["KAGGLE_API_TOKEN"] = token
    # Kaggle also supports the legacy ~/.kaggle/kaggle.json credential.  Give
    # every invocation a fresh empty HOME so a host or service-account file can
    # never silently replace the worker-only token boundary.
    with tempfile.TemporaryDirectory(prefix="gpu-control-kaggle-home-") as home:
        environment["HOME"] = home
        completed = subprocess.run(
            argv, shell=False, capture_output=True, text=True, timeout=60, check=False,
            env=environment,
        )
    return KaggleCommandResult(completed.returncode, completed.stdout, completed.stderr)


class KaggleBackend:
    """Recoverable, version-bound Kernel backend with no automatic resubmit."""

    def __init__(
        self,
        settings: ProviderSettings,
        *,
        runner: Callable[[tuple[str, ...]], KaggleCommandResult] | None = None,
        max_output_bytes: int | None = None,
        artifact_store: Any = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.settings = settings
        self.runner = runner or _default_runner
        self.max_output_bytes = max_output_bytes or settings.max_output_bytes
        self.clock = clock
        self._kernel_staging = KaggleKernelStaging(settings)
        self._result_capture = KaggleResultCapture(
            settings, command=self._command, inspect=self.inspect, artifact_store=artifact_store,
        )

    def _command(self, *args: str) -> KaggleCommandResult:
        result = self.runner(("kaggle", *args))
        if not isinstance(result, KaggleCommandResult):
            raise TypeError("Kaggle runner returned an invalid result")
        return result

    def _bridge(self, operation: str, kernel: str) -> Mapping[str, Any]:
        # The restricted subprocess environment deliberately omits PYTHONPATH.
        # Invoke the reviewed sibling script by its immutable packaged path so
        # the credential boundary does not depend on ambient import settings.
        bridge = Path(__file__).with_name("kaggle_bridge.py").resolve()
        result = self.runner((
            sys.executable, str(bridge), operation, kernel,
        ))
        if not isinstance(result, KaggleCommandResult):
            raise TypeError("Kaggle bridge runner returned an invalid result")
        return self._json(result, f"{operation} snapshot")

    def prepare(self, run: Mapping[str, Any]) -> dict[str, object]:
        return self._kernel_staging.prepare(run)

    def _json(
        self, result: KaggleCommandResult, label: str, *, require_mapping: bool = True,
    ) -> Any:
        if result.returncode != 0:
            raise RuntimeError(f"Kaggle {label} failed")
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Kaggle {label} returned invalid JSON") from exc
        if require_mapping and not isinstance(payload, Mapping):
            raise RuntimeError(f"Kaggle {label} returned an invalid object")
        return payload

    def _status(self, kernel: str) -> Mapping[str, Any]:
        return self._bridge("status", kernel)

    def _latest(self, kernel: str) -> Mapping[str, Any]:
        return self._bridge("latest", kernel)

    def quota_snapshot(self) -> object:
        """Read-only official CLI quota snapshot for signed worker evidence."""
        return self._json(
            self._command("quota", "--format", "json"), "quota", require_mapping=False,
        )

    @staticmethod
    def _version(status: Mapping[str, Any], *, allow_missing: bool = False) -> int:
        version = status.get("versionNumber", status.get("version"))
        minimum = 0 if allow_missing else 1
        if type(version) is not int or version < minimum:
            raise RuntimeError("Kaggle status did not identify an exact version")
        return version

    def start(self, run: dict) -> dict:
        if not self.settings.enable_kaggle:
            raise RuntimeError("Kaggle submission is disabled")
        prepared = self.prepare(run)
        required = run.get("plan", {}).get("runtime_seconds")
        if type(required) is not int or not 1 <= required <= 3600:
            raise ValueError("Kaggle runtime limit is invalid")
        quota = self.quota_snapshot()
        remaining = remaining_gpu_seconds(quota)
        if remaining is None or remaining < required:
            raise KaggleQuotaError("Kaggle GPU quota is unknown or insufficient")
        baseline = self._version(
            self._latest(str(prepared["kernel"])), allow_missing=True,
        )
        journal = {
            "kernel": prepared["kernel"], "source_sha": prepared["source_sha"],
            "baseline_version": baseline, "plan_fingerprint": run.get("fingerprint"),
            "image_digest": run.get("plan", {}).get("image_digest"),
            "runtime_seconds": required, "accelerator": prepared["accelerator"],
        }
        Path(str(prepared["stage"]), ".gpu-control-submission.json").write_text(
            json.dumps(journal, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8",
        )
        pushed = self._command(
            "kernels", "push", "-p", str(prepared["stage"]),
            "--accelerator", str(prepared["accelerator"]),
            "--timeout", str(required),
        )
        if pushed.returncode != 0:
            raise RuntimeError("Kaggle submission outcome unknown")
        match = re.search(r"\bKernel version ([1-9][0-9]*) successfully pushed\b", pushed.stdout)
        if match is None:
            raise RuntimeError("Kaggle submission outcome unknown")
        version = int(match.group(1))
        if version <= baseline:
            raise RuntimeError("Kaggle submission outcome unknown")
        self._status(f'{prepared["kernel"]}/{version}')
        owner, slug = str(prepared["kernel"]).split("/", 1)
        return self._handle(run, owner=owner, slug=slug, version=version,
                            source_sha=str(prepared["source_sha"]))

    @staticmethod
    def _handle(run: Mapping[str, Any], *, owner: str, slug: str, version: int,
                source_sha: str) -> dict[str, Any]:
        identity = provider_run_identity(run, "Kaggle")
        values = {
            "provider": "kaggle", "owner": owner, "kernel_slug": slug,
            "version": version, "source_sha": source_sha,
            **identity,
            "runtime_seconds": run.get("plan", {}).get("runtime_seconds"),
        }
        if (type(values["runtime_seconds"]) is not int or
                not 1 <= values["runtime_seconds"] <= 3600):
            raise ValueError("Kaggle run identity is incomplete")
        return values

    def start_candidate_bound(self, run: dict) -> dict:
        owner, slug, _source_sha, _accelerator = self._kernel_staging.manifest(run)
        binding = run.get("plan", {}).get("selection_binding")
        if not isinstance(binding, Mapping) or binding.get("resource_id") != f"{owner}/{slug}":
            raise ValueError("Kaggle candidate binding does not match the registered Kernel")
        return self.start(run)

    def reconcile(self, run: dict) -> dict | None:
        prepared = self.prepare(run)
        journal_path = Path(str(prepared["stage"]), ".gpu-control-submission.json")
        if not journal_path.is_file():
            return None
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
        if (journal.get("kernel") != prepared["kernel"] or
                journal.get("source_sha") != prepared["source_sha"] or
                journal.get("plan_fingerprint") != run.get("fingerprint") or
                journal.get("image_digest") != run.get("plan", {}).get("image_digest") or
                journal.get("runtime_seconds") != run.get("plan", {}).get("runtime_seconds") or
                journal.get("accelerator") != prepared["accelerator"]):
            raise RuntimeError("Kaggle reconciliation journal does not match the run")
        baseline = journal.get("baseline_version")
        current = self._latest(str(prepared["kernel"]))
        version = self._version(current)
        if type(baseline) is not int or version != baseline + 1:
            return None
        verify_kaggle_provider_source(prepared, version, command=self._command)
        owner, slug = str(prepared["kernel"]).split("/", 1)
        return self._handle(run, owner=owner, slug=slug, version=version,
                            source_sha=str(prepared["source_sha"]))

    def inspect(self, handle: dict) -> Observation:
        ref = f'{handle["owner"]}/{handle["kernel_slug"]}/{handle["version"]}'
        status = self._status(ref)
        state = str(status.get("status", "")).lower()
        if state in {"running", "queued", "pending"}:
            # Handles issued before runtime_seconds became explicit remain
            # readable.  Use the historical maximum, never a shorter guessed
            # lease, so an upgrade cannot prematurely classify a live job.
            runtime_seconds = handle.get("runtime_seconds", 3600)
            if type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 3600:
                raise ValueError("Kaggle provider handle runtime is invalid")
            deadline = (handle["started_at"] + runtime_seconds +
                        _PROVIDER_STARTUP_GRACE_SECONDS)
            if int(self.clock()) > deadline:
                # Kaggle exposes no dependable cancellation API.  Keep this
                # provider object non-terminal and block a replacement run;
                # never claim cleanup or silently submit a new version.
                return Observation("running", {
                    "provider": "kaggle", "kernel": ref,
                    "source_sha": handle["source_sha"],
                    "lifecycle_condition": "provider_deadline_exceeded",
                    "deadline_at": deadline, "cleanup_state": "unconfirmed",
                    "replacement_submission_allowed": False,
                })
            return Observation("running")
        logs, truncated = self.logs(handle)
        succeeded = state in {"complete", "completed", "succeeded"}
        return Observation("succeeded" if succeeded else "failed", {
            "provider": "kaggle", "kernel": ref, "source_sha": handle["source_sha"],
            "logs": logs, "logs_truncated": truncated,
        })

    def capture(self, handle: dict) -> Observation:
        return self._result_capture.capture(handle)

    def validate_candidate_observation(self, run: dict, observation: Observation) -> bool:
        _owner, _slug, source_sha, _accelerator = self._kernel_staging.manifest(run)
        return (is_successful_candidate_observation(observation, "kaggle", source_sha) and
                isinstance(observation.result.get("checksum"), str))

    def candidate_receipt_claims(self, handle: dict, observation: Observation) -> dict[str, Any]:
        if observation.state != "succeeded" or not isinstance(observation.result, Mapping):
            raise ValueError("Kaggle receipt requires a successful captured result")
        ref = f'{handle["owner"]}/{handle["kernel_slug"]}/{handle["version"]}'
        status = self._status(ref)
        if str(status.get("status", "")).lower() not in {"complete", "completed", "succeeded"}:
            raise RuntimeError("Kaggle Kernel is not terminal-successful")
        projection = {
            "kernel": ref,
            "version": handle["version"],
            "status": str(status.get("status", "")).lower(),
            "source_sha": handle["source_sha"],
            "device_model": observation.result.get("device"),
            "checkpoint_sha256": observation.result.get("checksum"),
        }
        return {
            "provider_execution_id": ref,
            "device_id": f'kaggle:{ref}:{observation.result.get("device")}',
            "evidence_source": "kaggle.official-client-status-and-cli-output",
            "provider_object_projection": projection,
        }

    def cleanup(self, handle: dict) -> None:
        if not self.inspect(handle).is_terminal:
            raise RuntimeError("Kaggle Kernel is not terminal; cleanup cannot be proven")

    def is_clean(self, handle: dict) -> bool:
        return self.inspect(handle).is_terminal

    def logs(self, handle: Mapping[str, Any]) -> tuple[str, bool]:
        ref = f'{handle["owner"]}/{handle["kernel_slug"]}/{handle["version"]}'
        result = self._command("kernels", "logs", ref)
        if result.returncode != 0:
            raise RuntimeError("Kaggle logs failed")
        return bounded_text((result.stdout,), self.max_output_bytes)

    def cancel(self, handle: dict) -> None:
        raise NotImplementedError("official Kaggle CLI does not provide reliable Kernel cancellation")

    def capabilities(self) -> dict[str, bool]:
        return {"cancellation_supported": False, "reconcile_without_create": True}
