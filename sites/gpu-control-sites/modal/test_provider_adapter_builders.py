"""Shared fixed-workload plans and authorization inputs for adapter tests."""
import hashlib

from provider_adapter_contract import (
    KAGGLE_WORKLOAD,
    REPOSITORY,
    SOURCE_SHA,
    canonical,
    prepare,
)


def provider_evidence():
    value = {
        "schema_version": 1,
        "workspace": "unjuno",
        "environment": "main",
        "usage_limit_usd": "30.00",
        "credits_used_usd": "0.15",
        "charges_usd": "0.00",
        "gpu": "T4",
        "hourly_price_usd": "0.000164",
        "price_source": "https://modal.com/pricing",
        "verified_at": 900,
        "expires_at": 1200,
    }
    return {**value, "evidence_id": hashlib.sha256(canonical(value)).hexdigest()}


def provider_evidence_at_usage(credits_used_usd: str):
    value = {key: item for key, item in provider_evidence().items() if key != "evidence_id"}
    value["credits_used_usd"] = credits_used_usd
    return {**value, "evidence_id": hashlib.sha256(canonical(value)).hexdigest()}


def prepared(workload=KAGGLE_WORKLOAD, parameters=None, runtime=300):
    return prepare("owner-1", {
        "workload": workload,
        "repository": REPOSITORY,
        "commit": SOURCE_SHA,
        "parameters": parameters or {},
        "runtime_seconds": runtime,
        "max_cost_usd": "0",
        "idempotency_key": "adapter-test-001",
    })


def submission(prepared_value):
    state = prepared_value["machine_state"]
    result = {
        "run_id": state["run_id"],
        "plan_fingerprint": state["plan_fingerprint"],
        "approved_plan": prepared_value["approved_plan"],
        "authorization": {
            "authorization_id": "a" * 32,
            "source": "chatgpt_mcp_write_confirmation",
            "authorized_at": 990,
            "expires_at": 1100,
        },
    }
    if prepared_value["approved_plan"]["provider"] == "huggingface_space":
        result["zero_gpu_completion"] = {
            "request_id": f"{state['run_id']}-{state['plan_fingerprint'][:12]}",
            "capability": "b" * 64,
            "expires_at": 1100,
        }
    return result
