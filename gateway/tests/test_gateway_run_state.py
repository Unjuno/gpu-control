from gpu_gateway.experiment_api_contracts import ListInput
from gpu_gateway.run_state import GATEWAY_RUN_STATE_VALUES, TERMINAL_RUN_STATES
from gpu_gateway.service import TERMINAL as SERVICE_TERMINAL
from gpu_gateway.experiment_api import TERMINAL as API_TERMINAL


def test_list_state_schema_uses_gateway_run_state_vocabulary() -> None:
    schema = ListInput.model_json_schema()
    state_schema = schema["properties"]["state"]["anyOf"][0]

    assert tuple(state_schema["enum"]) == GATEWAY_RUN_STATE_VALUES
    assert ListInput(state="succeeded").state == "succeeded"


def test_terminal_consumers_share_gateway_terminal_states() -> None:
    assert SERVICE_TERMINAL is API_TERMINAL
    assert SERVICE_TERMINAL == TERMINAL_RUN_STATES
    assert TERMINAL_RUN_STATES <= set(GATEWAY_RUN_STATE_VALUES)
