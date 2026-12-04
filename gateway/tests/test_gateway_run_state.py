import re
from pathlib import Path

from gpu_gateway.experiment_api_contracts import ListInput
from gpu_gateway.run_state import (
    GATEWAY_RUN_STATE_VALUES,
    PROVIDER_ACTIVE_RUN_STATES,
    TERMINAL_RUN_STATE_VALUES,
    TERMINAL_RUN_STATES,
    TERMINAL_RUN_STATES_SQL,
)
from gpu_gateway.service import TERMINAL_RUN_STATES as SERVICE_TERMINAL
from gpu_gateway.experiment_api import TERMINAL_RUN_STATES as API_TERMINAL


def test_list_state_schema_uses_gateway_run_state_vocabulary() -> None:
    schema = ListInput.model_json_schema()
    state_schema = schema["properties"]["state"]["anyOf"][0]

    assert tuple(state_schema["enum"]) == GATEWAY_RUN_STATE_VALUES
    assert ListInput(state="succeeded").state == "succeeded"


def test_terminal_consumers_share_gateway_terminal_states() -> None:
    assert SERVICE_TERMINAL is API_TERMINAL
    assert SERVICE_TERMINAL == TERMINAL_RUN_STATES
    assert TERMINAL_RUN_STATES <= set(GATEWAY_RUN_STATE_VALUES)


def test_postgresql_terminal_guard_matches_the_gateway_run_state_owner() -> None:
    sql = (Path(__file__).parents[1] / "deploy" / "database-runtime-roles.sql").read_text(
        encoding="utf-8"
    )
    guard = re.search(r"current_state\s+NOT\s+IN\s*\(([^)]*)\)", sql)

    assert guard is not None
    assert tuple(re.findall(r"'([^']+)'", guard.group(1))) == TERMINAL_RUN_STATE_VALUES


def test_backup_quiescence_uses_the_shared_sql_state_list() -> None:
    source = (Path(__file__).parents[1] / "deploy" / "backup_generation.py").read_text(
        encoding="utf-8"
    )

    assert "from gpu_gateway.run_state import TERMINAL_RUN_STATES_SQL" in source
    assert "state NOT IN ({TERMINAL_RUN_STATES_SQL})" in source
    assert "TERMINAL_STATES = \"'succeeded','failed','cancelled','expired'\"" not in source
    assert TERMINAL_RUN_STATES_SQL == "'succeeded','failed','cancelled','expired'"


def test_provider_active_run_state_subset_has_one_owner() -> None:
    package = Path(__file__).parents[1] / "gpu_gateway"
    expected = ("submitting", "submit_unknown", "running")

    assert PROVIDER_ACTIVE_RUN_STATES == expected
    assert set(PROVIDER_ACTIVE_RUN_STATES) <= set(GATEWAY_RUN_STATE_VALUES)
    for name in (
        "worker.py", "provider_account_lease_store.py", "service.py",
        "sites_delegation.py",
    ):
        source = (package / name).read_text(encoding="utf-8")
        assert "PROVIDER_ACTIVE_RUN_STATES" in source
        assert '("submitting", "submit_unknown", "running")' not in source
