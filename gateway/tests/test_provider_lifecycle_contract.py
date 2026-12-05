import json
from pathlib import Path

import pytest

from gpu_gateway.backend_contracts import Observation
from gpu_gateway.provider_lifecycle_contract import PROVIDER_OBSERVATION_STATES


CONTRACT_PATH = (
    Path(__file__).resolve().parents[2]
    / "sites/gpu-control-sites/contracts/provider-lifecycle-states.json"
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
