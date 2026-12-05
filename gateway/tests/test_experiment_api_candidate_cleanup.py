from dataclasses import replace
from decimal import Decimal
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select

from experiment_api_test_support import (
    REPOSITORY,
    SOURCE_SHA,
    _seed_bound_gpu_candidate,
    _write_bound_gpu_candidate,
)
from gpu_control.capabilities import CostBreakdown, CostClassification, OverageBehavior
from gpu_gateway import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401
from gpu_gateway._provider_runtime.contracts import Observation as ProviderRuntimeObservation
from gpu_gateway.contracts import PlanV2, plan_fingerprint
from gpu_gateway.experiment_api import invoke
from gpu_gateway.registry import ProviderRegistration
from gpu_gateway.run_schema import control
from gpu_gateway.service import Principal
from gpu_gateway.worker import Worker


def test_free_candidate_backend_success_requires_bound_receipt_and_confirmed_cleanup(system, monkeypatch):
    workload, evidence, provider_key, provider_key_id, expires_at = _seed_bound_gpu_candidate(system)
    free_evidence = replace(
        evidence,
        cost_classification=CostClassification.FREE,
        costs=CostBreakdown(
            accelerator_usd=Decimal("0"), cpu_usd=Decimal("0"),
            memory_usd=Decimal("0"), storage_usd=Decimal("0"),
            egress_usd=Decimal("0"), other_usd=Decimal("0"),
        ),
        hard_spend_cap_enforced=True,
        overage_behavior=OverageBehavior.NOT_APPLICABLE,
    )
    _write_bound_gpu_candidate(
        system, free_evidence, provider_key, provider_key_id,
        version=2, observed_at=int(system.clock()), expires_at=expires_at,
    )
    adapter_key = Ed25519PrivateKey.generate()
    adapter_public = adapter_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    system.service.settings = replace(
        system.service.settings,
        candidate_receipt_public_keys_json=json.dumps({
            "adapter:modal:gateway-v1": adapter_public.decode("ascii"),
        }),
        candidate_receipt_signing_key_id="adapter:modal:gateway-v1",
        candidate_receipt_signing_key_pem=adapter_key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    prepared = invoke(system.service, system.owner, "experiment_prepare", {
        "repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "gpu",
        "parameters": {}, "runtime_seconds": 120, "max_cost_usd": "0.10",
        "requires_gpu": True, "idempotency_key": "free-gpu-bound-success-001",
    })
    run_id = prepared["machine_state"]["run_id"]
    plan = PlanV2.model_validate_json(json.dumps(
        system.service.get(system.owner, run_id)["plan"], allow_nan=False,
    ))
    assert plan.cost_evidence.classification == "FREE"
    assert plan.cost_evidence.additional_cost_usd == Decimal("0")

    class FakeCandidateBackend:
        def __init__(self):
            self.created = 0
            self.captured = 0
            self.cleaned = False
            self.handle = None
            self.result = {
                "schema_version": 2, "run_id": run_id,
                "source_sha": plan.source_sha,
                "plan_fingerprint": plan_fingerprint(plan),
                "provider": plan.provider, "image_digest": plan.image_digest,
                "simulation": False, "gpu_used": True,
                "device": "NVIDIA A10", "exit_code": 0,
                "started_at": int(system.clock()),
                "finished_at": int(system.clock()) + 1,
                "runtime_seconds": 1.0, "metrics": {"iterations": 4},
                "checks": [], "checksum": "f" * 64, "artifacts": [],
                "known_cost_usd": "0", "cost_classification": "FREE",
                "cleanup_state": "pending",
            }

        def start_candidate_bound(self, job):
            self.created += 1
            saved_plan = PlanV2.model_validate_json(json.dumps(job["plan"], allow_nan=False))
            assert saved_plan.selection_binding.resource_id == free_evidence.resource_id
            self.handle = {
                "provider_execution_id": "fake-pod-1",
                "resource_id": saved_plan.selection_binding.resource_id,
            }
            return self.handle

        def validate_candidate_observation(self, job, observation):
            return bool(
                self.handle is not None and
                self.handle["resource_id"] == job["plan"]["selection_binding"]["resource_id"]
            )

        def capture(self, handle):
            self.captured += 1
            assert handle == self.handle
            return ProviderRuntimeObservation("succeeded", self.result)

        def candidate_receipt_claims(self, handle, observation):
            assert observation.result == self.result
            return {
                "provider_execution_id": handle["provider_execution_id"],
                "device_id": "GPU-test-uuid",
                "evidence_source": "modal.sandbox.get",
                "provider_object_projection": {
                    "id": handle["provider_execution_id"],
                    "resource_id": handle["resource_id"],
                    "state": "EXITED", "device_id": "GPU-test-uuid",
                },
            }

        def cancel(self, _handle):
            raise AssertionError("successful candidate run must not be cancelled")

        def reconcile(self, _job):
            raise AssertionError("persisted candidate handle must be reused")

        def cleanup(self, handle):
            assert handle == self.handle
            self.cleaned = True

        def is_clean(self, _handle):
            return self.cleaned

    backend = FakeCandidateBackend()
    system.service.registry["modal"] = ProviderRegistration(
        "modal", "fake_candidate_backend", lambda _settings: True,
        lambda _settings: backend, supports_candidate_binding=True,
    )
    browser = Principal(system.owner.owner, system.owner.scopes, browser=True)
    system.service.approve(browser, run_id, prepared["machine_state"]["plan_fingerprint"])
    assert system.service.submit(system.owner, run_id)["state"] == "queued"
    monkeypatch.setattr("gpu_gateway.worker_submission.load_workloads",
                        lambda _source=None: system.service.workloads)
    assert Worker(system.store, system.service.settings, {"modal": backend},
                  system.clock, registry=system.service.registry).tick()
    system.clock.advance(2)
    assert Worker(system.store, system.service.settings, {"modal": backend},
                  system.clock, registry=system.service.registry).tick()

    final = system.service.get(system.owner, run_id)
    with system.store.engine.connect() as connection:
        active = connection.execute(select(control.c.active_count)).scalar_one()
    assert final["state"] == "succeeded"
    assert final["result"]["cleanup_state"] == "complete"
    assert final["result"]["gpu_used"] is True
    assert final["result"]["checks"] == ["candidate_resource_verified", "device_identity_verified"]
    assert final["result"]["candidate_receipt"]["payload"]["resource_id"] == free_evidence.resource_id
    assert backend.created == backend.captured == 1
    assert backend.cleaned is True
    assert active == 0
