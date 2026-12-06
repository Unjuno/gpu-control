import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from gpu_gateway.backend_contracts import ArtifactPayload, Observation
from gpu_gateway.provider_lifecycle_contract import PROVIDER_OBSERVATION_STATES


CONTRACT_PATH = (
    Path(__file__).resolve().parents[2]
    / "sites/gpu-control-sites/contracts/provider-lifecycle-states.json"
)
OBSERVATION_CASES_PATH = (
    Path(__file__).resolve().parents[2]
    / "sites/gpu-control-sites/contracts/provider-observation-cases.json"
)


def test_gateway_observation_states_match_canonical_lifecycle_contract() -> None:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert PROVIDER_OBSERVATION_STATES == tuple(contract["provider_observation_states"])


@pytest.mark.parametrize("state", ["running", "succeeded", "failed", "cancelled"])
def test_gateway_observation_accepts_canonical_provider_states(state: str) -> None:
    assert Observation(state).state == state


def test_gateway_observation_rejects_unknown_provider_state() -> None:
    with pytest.raises(ValueError, match="unsupported state"):
        Observation("queued")


@pytest.mark.parametrize("result", ["invalid", []])
def test_gateway_observation_rejects_non_object_result(result: object) -> None:
    with pytest.raises(ValueError, match="invalid result payload"):
        Observation("succeeded", result)  # type: ignore[arg-type]


def test_gateway_observation_rejects_non_tuple_artifacts() -> None:
    with pytest.raises(ValueError, match="invalid artifact payloads"):
        Observation("succeeded", {}, [])  # type: ignore[arg-type]


def test_gateway_observation_rejects_non_artifact_tuple_members() -> None:
    with pytest.raises(ValueError, match="invalid artifact payloads"):
        Observation("succeeded", {}, (object(),))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("artifact_id", "data", "media_type", "message"),
    [
        (1, b"data", "application/json", "invalid artifact ID"),
        ("result.json", "data", "application/json", "invalid artifact bytes"),
        ("result.json", b"data", None, "invalid artifact media type"),
    ],
)
def test_artifact_payload_enforces_its_declared_field_types(
    artifact_id: object, data: object, media_type: object, message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        ArtifactPayload(artifact_id, data, media_type)  # type: ignore[arg-type]


@pytest.mark.parametrize("receipt", ["invalid", []])
def test_gateway_observation_rejects_non_object_candidate_receipt(receipt: object) -> None:
    with pytest.raises(ValueError, match="invalid candidate receipt"):
        Observation("succeeded", {}, (), receipt)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (SimpleNamespace(state="succeeded", result=[]), "invalid result payload"),
        (SimpleNamespace(state="succeeded", result={}, artifacts=[]), "invalid artifact payloads"),
        (SimpleNamespace(state="succeeded", result={}, candidate_receipt=[]), "invalid candidate receipt"),
    ],
)
def test_gateway_normalization_enforces_the_observation_contract(value: object, message: str) -> None:
    from gpu_gateway.backend_contracts import normalize_observation

    with pytest.raises(ValueError, match=message):
        normalize_observation(value, expected_run_id="a" * 32)


def test_gateway_observation_consumes_shared_cross_runtime_cases() -> None:
    from gpu_gateway.backend_contracts import normalize_observation

    cases = json.loads(OBSERVATION_CASES_PATH.read_text(encoding="utf-8"))
    assert cases["schema_version"] == 1
    expected_run_id = cases["expected_run_id"]

    def value_for(example):
        if "result" in example:
            result = example["result"]
        else:
            result = {}
            if example["cleanup_state"] is not None:
                result["cleanup_state"] = example["cleanup_state"]
            if example["result_run_id"] is not None:
                result["run_id"] = example["result_run_id"]
            result = result or None
        return SimpleNamespace(state=example["state"], result=result)

    for example in cases["valid"]:
        normalized = normalize_observation(
            value_for(example), expected_run_id=expected_run_id,
        )
        assert normalized.state == example["state"], example["name"]

    failure_messages = {
        "state": "unsupported state",
        "result": "invalid result payload",
        "cleanup": "invalid provider cleanup claim",
        "run_id": "different run",
    }
    for example in cases["invalid"]:
        with pytest.raises(ValueError, match=failure_messages[example["failure"]]):
            normalize_observation(value_for(example), expected_run_id=expected_run_id)
