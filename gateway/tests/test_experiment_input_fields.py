import pytest
from pydantic import ValidationError

from gpu_gateway.contracts import PlanV2
from gpu_gateway.experiment_api_contracts import ListInput, PrepareInput
from gpu_gateway.experiment_input_fields import (
    IDEMPOTENCY_KEY_MAX_LENGTH,
    IDEMPOTENCY_KEY_MIN_LENGTH,
    IDEMPOTENCY_KEY_PATTERN,
    GATEWAY_RUNTIME_MAX_SECONDS,
    GATEWAY_RUNTIME_MIN_SECONDS,
    MAX_COST_USD_PATTERN,
    WORKLOAD_ID_MAX_LENGTH,
    WORKLOAD_ID_MIN_LENGTH,
)
from gpu_gateway.service import Prepare
from gpu_gateway.workload_config import Workload


@pytest.mark.parametrize("model", (Prepare, PrepareInput))
def test_prepare_models_publish_the_shared_field_contracts(model) -> None:
    fields = model.model_json_schema()["properties"]

    assert fields["max_cost_usd"]["pattern"] == MAX_COST_USD_PATTERN
    key_schema = fields["idempotency_key"]
    assert key_schema["minLength"] == IDEMPOTENCY_KEY_MIN_LENGTH
    assert key_schema["maxLength"] == IDEMPOTENCY_KEY_MAX_LENGTH
    assert key_schema["pattern"] == IDEMPOTENCY_KEY_PATTERN


@pytest.mark.parametrize(
    "model,field_name",
    (
        (Prepare, "workload"),
        (PrepareInput, "workload"),
        (ListInput, "workload"),
        (PlanV2, "workload"),
    ),
)
def test_workload_fields_publish_shared_identifier_bounds(model, field_name) -> None:
    field = model.model_json_schema()["properties"][field_name]
    if "anyOf" in field:
        field = field["anyOf"][0]

    assert field["minLength"] == WORKLOAD_ID_MIN_LENGTH
    assert field["maxLength"] == WORKLOAD_ID_MAX_LENGTH


@pytest.mark.parametrize(
    "model,field_name",
    (
        (Prepare, "runtime_seconds"),
        (PrepareInput, "runtime_seconds"),
        (Workload, "max_runtime_seconds"),
    ),
)
def test_gateway_runtime_fields_publish_shared_limits(model, field_name) -> None:
    field = model.model_json_schema()["properties"][field_name]

    assert field["minimum"] == GATEWAY_RUNTIME_MIN_SECONDS
    assert field["maximum"] == GATEWAY_RUNTIME_MAX_SECONDS


@pytest.mark.parametrize("value", (0, 3601))
def test_gateway_runtime_models_reject_values_outside_shared_limits(value) -> None:
    requests = (
        (Prepare, {"workload": "demo", "idempotency_key": "valid-runtime-key"}, "runtime_seconds"),
        (PrepareInput, {
            "repository": "owner/repo", "commit": "a" * 40,
            "workload": "demo", "idempotency_key": "valid-runtime-key",
        }, "runtime_seconds"),
        (Workload, {"provider": "demo"}, "max_runtime_seconds"),
    )
    for model, fields, runtime_field in requests:
        with pytest.raises(ValidationError):
            model(**fields, **{runtime_field: value})


@pytest.mark.parametrize("value", ("0", "0.000001", "1", "999.999999"))
def test_both_prepare_models_accept_the_same_bounded_cost_strings(value) -> None:
    Prepare(workload="demo", max_cost_usd=value, idempotency_key="valid-key")
    PrepareInput(
        repository="owner/repo", commit="a" * 40, workload="demo",
        max_cost_usd=value, idempotency_key="valid-key",
    )


@pytest.mark.parametrize("value", ("00", "-1", "1000", "1.", "0.0000001", "NaN"))
def test_both_prepare_models_reject_the_same_invalid_cost_strings(value) -> None:
    for model, kwargs in (
        (Prepare, {"workload": "demo", "idempotency_key": "valid-key"}),
        (PrepareInput, {
            "repository": "owner/repo", "commit": "a" * 40,
            "workload": "demo", "idempotency_key": "valid-key",
        }),
    ):
        with pytest.raises(ValidationError):
            model(max_cost_usd=value, **kwargs)


@pytest.mark.parametrize("value", ("12345678", "a" * 128, "with.dot:and-hyphen_1"))
def test_both_prepare_models_accept_the_same_idempotency_keys(value) -> None:
    Prepare(workload="demo", idempotency_key=value)
    PrepareInput(
        repository="owner/repo", commit="a" * 40, workload="demo",
        idempotency_key=value,
    )


@pytest.mark.parametrize("value", ("short7!", "a" * 129, "key with space"))
def test_both_prepare_models_reject_the_same_idempotency_keys(value) -> None:
    for model, kwargs in (
        (Prepare, {"workload": "demo", "max_cost_usd": "0.10"}),
        (PrepareInput, {
            "repository": "owner/repo", "commit": "a" * 40,
            "workload": "demo", "max_cost_usd": "0.10",
        }),
    ):
        with pytest.raises(ValidationError):
            model(idempotency_key=value, **kwargs)
