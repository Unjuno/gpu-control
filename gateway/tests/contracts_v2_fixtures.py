from decimal import Decimal

from gpu_gateway.contracts import PlanV2, ResultV2


def plan_v2():
    return PlanV2(
        schema_version=2,
        repository="Unjuno/orbitune",
        source_sha="a" * 40,
        workload="cpu-smoke-v1",
        workload_manifest_digest="b" * 64,
        image_digest="sha256:" + "c" * 64,
        parameters={"iterations": 3},
        provider="local_cpu",
        device_requirement={"kind": "cpu", "gpu_required": False},
        runtime_seconds=30,
        max_cost_usd=Decimal("0"),
        cost_evidence={
            "classification": "LOCAL",
            "additional_cost_usd": Decimal("0"),
            "reference": "operator-local-cpu-policy-v1",
            "observed_at": 100,
            "expires_at": 200,
        },
        authorization_policy_version="local-cpu-v1",
    )


def result_v2(plan, fingerprint):
    return ResultV2(
        schema_version=2,
        run_id="d" * 32,
        source_sha=plan.source_sha,
        plan_fingerprint=fingerprint,
        provider="local_cpu",
        image_digest=plan.image_digest,
        simulation=False,
        gpu_used=False,
        device="cpu",
        exit_code=0,
        started_at=110,
        finished_at=111,
        runtime_seconds=1.0,
        metrics={"checksum": 42},
        artifacts=[],
        known_cost_usd=Decimal("0"),
        cost_classification="LOCAL",
        cleanup_state="complete",
    )
