import ast
import re
from pathlib import Path

from gpu_gateway.experiment_api_contracts import ListInput
from gpu_gateway.run_state import (
    GATEWAY_RUN_STATE_VALUES,
    PROVIDER_ACTIVE_RUN_STATES,
    RUN_CLEANUP_SETTLED_STATES,
    RUN_CLEANUP_STATE_COMPLETE,
    RUN_CLEANUP_STATE_NOT_REQUIRED,
    RUN_CLEANUP_STATE_PENDING,
    RUN_CLEANUP_STATE_UNKNOWN,
    RUN_CLEANUP_STATE_VALUES,
    TERMINAL_RUN_STATE_VALUES,
    TERMINAL_RUN_STATES,
    TERMINAL_RUN_STATES_SQL,
)
from gpu_gateway.service import TERMINAL_RUN_STATES as SERVICE_TERMINAL
from gpu_gateway.experiment_run_api import TERMINAL_RUN_STATES as API_TERMINAL
from gpu_gateway.contracts import ResultV2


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
        "worker.py", "provider_account_lease_store.py", "experiment_submission.py",
        "sites_delegation.py",
    ):
        source = (package / name).read_text(encoding="utf-8")
        assert "PROVIDER_ACTIVE_RUN_STATES" in source
        assert '("submitting", "submit_unknown", "running")' not in source


def test_gateway_cleanup_vocabulary_has_one_owner() -> None:
    assert RUN_CLEANUP_STATE_VALUES == (
        RUN_CLEANUP_STATE_UNKNOWN,
        RUN_CLEANUP_STATE_PENDING,
        RUN_CLEANUP_STATE_COMPLETE,
        RUN_CLEANUP_STATE_NOT_REQUIRED,
    )
    assert RUN_CLEANUP_SETTLED_STATES == (
        RUN_CLEANUP_STATE_COMPLETE,
        RUN_CLEANUP_STATE_NOT_REQUIRED,
    )
    result_schema = ResultV2.model_json_schema()
    assert result_schema["properties"]["cleanup_state"]["enum"] == list(RUN_CLEANUP_STATE_VALUES)

    package = Path(__file__).parents[1] / "gpu_gateway"
    state_consumers = {
        "contracts.py": {"RunCleanupState", "RUN_CLEANUP_STATE_COMPLETE"},
        "worker.py": {"RUN_CLEANUP_STATE_VALUES", "RUN_CLEANUP_STATE_UNKNOWN"},
        "worker_recovery.py": {"RUN_CLEANUP_STATE_COMPLETE", "RUN_CLEANUP_STATE_PENDING"},
        "local_backend.py": {"RUN_CLEANUP_STATE_PENDING"},
        "experiment_plan_admission.py": {"RUN_CLEANUP_STATE_COMPLETE"},
        "experiment_artifact_api.py": {"RUN_CLEANUP_SETTLED_STATES", "TERMINAL_RUN_STATES"},
        "experiment_run_api.py": {"RUN_CLEANUP_STATE_UNKNOWN"},
        "provider_account_lease_store.py": {
            "RUN_CLEANUP_STATE_COMPLETE", "RUN_CLEANUP_STATE_NOT_REQUIRED",
            "RUN_CLEANUP_STATE_PENDING",
        },
        "owner_migration.py": {"RUN_CLEANUP_SETTLED_STATES"},
        "run_schema.py": {"RUN_CLEANUP_STATE_UNKNOWN"},
    }
    for module_name, names in state_consumers.items():
        source = (package / module_name).read_text(encoding="utf-8")
        assert "from .run_state import" in source, module_name
        assert all(name in source for name in names), module_name

    for module_name in (
        "worker.py", "worker_recovery.py", "service.py", "experiment_plan_admission.py", "experiment_api.py",
        "experiment_run_api.py", "experiment_artifact_api.py",
        "provider_account_lease_store.py", "owner_migration.py",
    ):
        source = (package / module_name).read_text(encoding="utf-8")
        assert '{"complete", "not_required"}' not in source, module_name
        assert '{"not_required", "pending", "complete", "unknown"}' not in source, module_name


def test_runpod_lease_coordinator_defines_pre_submission_finish_once() -> None:
    coordinator = (
        Path(__file__).parents[1]
        / "gpu_gateway"
        / "runpod_account_lease_coordinator.py"
    )
    tree = ast.parse(coordinator.read_text(encoding="utf-8"), filename=str(coordinator))
    implementation = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef)
        and node.name == "RunPodAccountLeaseCoordinator"
    )
    definitions = [
        node for node in implementation.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "finish_pre_submission_abort"
    ]

    assert len(definitions) == 1
