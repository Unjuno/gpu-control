from __future__ import annotations

import logging
import time

from .workload_registry import load_workloads
from .config import Settings
from .free_provider_inventory import (
    HF_SPACE_SOURCE, HF_SPACE_SOURCE_REVISION, KAGGLE_SOURCE,
    KAGGLE_SOURCE_REVISION, collect_huggingface_space_inventory,
    collect_kaggle_inventory,
)
from .provider_evidence import build_signed_observation
from .runpod_inventory import (
    OBSERVATION_TTL_SECONDS,
    RUNPOD_CATALOG_SPEC_REVISION,
    SOURCE as RUNPOD_EVIDENCE_SOURCE,
    collect_runpod_inventory,
    default_client as runpod_evidence_client,
)
from .store import Store
from gpu_gateway._provider_runtime.kaggle_backend import KaggleBackend
from gpu_gateway._provider_runtime.huggingface_space_backend import HuggingFaceSpaceBackend


logger = logging.getLogger("gpu_gateway.worker")
PROVIDER_EVIDENCE_POLL_INTERVAL_SECONDS = 60


class ProviderEvidenceCollector:
    """Collect and persist signed provider observations without running jobs."""

    def __init__(self, store: Store, settings: Settings, clock=time.time, *, role="worker"):
        self.store = store
        self.settings = settings
        self.clock = clock
        self.role = role
        self.last_runpod_attempt_at = 0
        self.last_free_provider_attempt_at = 0

    def collect_due_runpod(self, now: int) -> None:
        """Poll the RunPod catalog only from an enabled, idle normal worker."""
        if (self.role != "worker" or not self.settings.enable_runpod_evidence or
                not self.settings.runpod_api_key or
                now - self.last_runpod_attempt_at < PROVIDER_EVIDENCE_POLL_INTERVAL_SECONDS):
            return
        try:
            workloads = load_workloads()
            if not any(workload.provider == "runpod" and workload.provider_resource_id and
                       workload.provider_data_center_id for workload in workloads.values()):
                return
            self.last_runpod_attempt_at = now
            payload = collect_runpod_inventory(
                workloads, runpod_evidence_client(self.settings.runpod_api_key),
                observed_at=now, expires_at=now + OBSERVATION_TTL_SECONDS,
            )
            stored = self.store.provider_observations.read("runpod")
            version = (stored["version"] if stored else 0) + 1
            self.persist(
                provider="runpod", source=RUNPOD_EVIDENCE_SOURCE,
                source_revision=RUNPOD_CATALOG_SPEC_REVISION,
                version=version, expires_at=now + OBSERVATION_TTL_SECONDS,
                payload=payload, observed_at=now,
            )
        except Exception:
            # Provider polling is advisory and must never interrupt queue work.
            # Avoid exception text because HTTP/provider errors may include data.
            logger.warning("RunPod capability observation was not updated")

    def collect_due_free_providers(self, now: int) -> None:
        """Publish authenticated included-quota evidence; never execute work."""
        if (self.role != "worker" or
                now - self.last_free_provider_attempt_at < PROVIDER_EVIDENCE_POLL_INTERVAL_SECONDS):
            return
        enabled = (self.settings.enable_kaggle_evidence or
                   self.settings.enable_huggingface_space_evidence)
        if not enabled:
            return
        self.last_free_provider_attempt_at = now
        try:
            workloads = load_workloads()
        except Exception:
            logger.warning("Free-provider capability observations were not updated")
            return
        jobs = []
        if self.settings.enable_kaggle_evidence:
            jobs.append((
                "kaggle", KAGGLE_SOURCE, KAGGLE_SOURCE_REVISION,
                lambda: collect_kaggle_inventory(
                    workloads, KaggleBackend(self.settings).quota_snapshot(),
                    observed_at=now, expires_at=now + OBSERVATION_TTL_SECONDS),
            ))
        if self.settings.enable_huggingface_space_evidence:
            jobs.append((
                "huggingface_space", HF_SPACE_SOURCE, HF_SPACE_SOURCE_REVISION,
                lambda: collect_huggingface_space_inventory(
                    workloads,
                    (space_backend := HuggingFaceSpaceBackend(self.settings)).quota_snapshot(),
                    verified_space_ids=space_backend.verified_space_ids(workloads),
                    observed_at=now, expires_at=now + OBSERVATION_TTL_SECONDS),
            ))
        for provider, source, revision, collect in jobs:
            try:
                payload = collect()
                stored = self.store.provider_observations.read(provider)
                version = (stored["version"] if stored else 0) + 1
                self.persist(
                    provider=provider, source=source, source_revision=revision,
                    version=version, expires_at=now + OBSERVATION_TTL_SECONDS,
                    payload=payload, observed_at=now,
                )
            except Exception:
                logger.warning("%s capability observation was not updated", provider)

    def persist(self, *, provider: str, source: str, source_revision: str,
                version: int, expires_at: int, payload: dict,
                observed_at: int | None = None) -> bool:
        """Sign and persist a bounded observation; supervisors cannot publish."""
        if self.role != "worker":
            raise RuntimeError("provider observations may only be published by the worker")
        private_key = self.settings.provider_evidence_signing_key_pem
        key_id = self.settings.provider_evidence_signing_key_id
        trusted_keys = self.settings.provider_evidence_trusted_keys
        if private_key is None or not key_id:
            raise RuntimeError("provider evidence signing is not configured")
        observed_at = int(self.clock()) if observed_at is None else observed_at
        envelope = build_signed_observation(
            provider=provider,
            source=source,
            source_revision=source_revision,
            version=version,
            observed_at=observed_at,
            expires_at=expires_at,
            payload=payload,
            key_id=key_id,
            private_key_pem=private_key,
        )
        return self.store.provider_observations.write(
            envelope, trusted_keys, now=observed_at)
