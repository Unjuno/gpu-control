from decimal import Decimal

import pytest

from gpu_control.capabilities import (
    Availability,
    CapabilityEvidence,
    CostBreakdown,
    CostClassification,
    QuotaEvidence,
    OverageBehavior,
)
from gpu_control.selection import (
    SelectionBlocker,
    revalidate_approved_candidate,
    select_candidate,
)
from gpu_control.workloads import (
    AcceleratorKind,
    NetworkRequirement,
    ResultTransport,
    WorkloadRequirements,
)


SHA = "0123456789abcdef0123456789abcdef01234567"
NOW = "2026-10-28T00:30:00Z"


def requirements(**overrides):  # type: ignore[no-untyped-def]
    values = {
        "workload_id": "tiny-lm-t4",
        "source_repository": "example/tiny-lm",
        "source_sha": SHA,
        "operating_system": "linux",
        "architecture": "x86_64",
        "accelerator_kind": AcceleratorKind.GPU,
        "gpu_profile": "cheap-24gb",
        "gpu_count": 1,
        "minimum_vram_mib": 24576,
        "minimum_cpu_cores": Decimal("1"),
        "minimum_memory_mib": 4096,
        "max_runtime_seconds": 600,
        "network_requirement": NetworkRequirement.DISABLED,
        "result_transport": ResultTransport.SHARED_FILESYSTEM,
        "max_result_bytes": 1024 * 1024,
        "cancellation_required": True,
        "cleanup_proof_required": True,
    }
    values.update(overrides)
    return WorkloadRequirements(**values)


def evidence(provider="modal", resource_id="resource-1", **overrides):  # type: ignore[no-untyped-def]
    values = {
        "provider": provider,
        "resource_id": resource_id,
        "availability": Availability.AVAILABLE,
        "cost_classification": CostClassification.PAID,
        "costs": CostBreakdown(
            accelerator_usd=Decimal("0.10"), cpu_usd=Decimal("0.01"),
            memory_usd=Decimal("0.01"), storage_usd=Decimal("0"),
            egress_usd=Decimal("0"), other_usd=Decimal("0"),
        ),
        "hard_spend_cap_enforced": True,
        "overage_behavior": OverageBehavior.STOPS,
        "evidence_reference": "provider-check:fixture",
        "evidence_source": "synthetic-fixture",
        "observed_at_utc": "2026-10-28T00:00:00Z",
        "valid_until_utc": "2026-10-28T01:00:00Z",
        "supported_operating_systems": ("linux",),
        "supported_architectures": ("x86_64",),
        "accelerator_kind": AcceleratorKind.GPU,
        "gpu_profiles": ("cheap-24gb",),
        "max_gpu_count": 1,
        "max_vram_mib": 24576,
        "max_cpu_cores": Decimal("2"),
        "max_memory_mib": 8192,
        "max_runtime_seconds": 3600,
        "max_result_bytes": 2 * 1024 * 1024,
        "network_modes_supported": (NetworkRequirement.DISABLED,),
        "result_transports": (ResultTransport.SHARED_FILESYSTEM,),
        "cancellation_supported": True,
        "cleanup_proof_supported": True,
    }
    values.update(overrides)
    return CapabilityEvidence(**values)
