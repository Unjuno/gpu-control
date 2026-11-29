import pytest

from gpu_control.execution import ExecutionGateError, _load_json_object as load_plan_json
from gpu_control.json_object import JsonObjectError, load_json_object


def test_json_object_rejects_duplicate_keys_and_non_objects() -> None:
    with pytest.raises(JsonObjectError, match="duplicate field: run_id"):
        load_json_object('{"run_id":"a","run_id":"b"}', "run")

    with pytest.raises(JsonObjectError, match="must be a JSON object"):
        load_json_object('["not", "an object"]', "run")


def test_json_object_enforces_encoded_byte_limit_before_decoding() -> None:
    value = '{"é":1}'
    assert len(value) < len(value.encode("utf-8"))

    with pytest.raises(JsonObjectError, match="input exceeds the limit"):
        load_json_object(
            value,
            "capture",
            max_bytes=len(value),
            too_large_message="capture input exceeds the limit",
        )


def test_json_object_preserves_caller_specific_decode_messages() -> None:
    with pytest.raises(JsonObjectError, match="capture must be bounded JSON"):
        load_json_object(
            "{invalid",
            "capture",
            invalid_json_message="capture must be bounded JSON",
        )

    with pytest.raises(JsonObjectError, match="capture must be valid UTF-8 text"):
        load_json_object(
            '{"value":"\ud800"}',
            "capture",
            max_bytes=100,
            invalid_utf8_message="capture must be valid UTF-8 text",
        )


def test_execution_plan_json_has_a_bounded_input_size() -> None:
    oversized = '{"provider":"runpod"}' + " " * (64 * 1024)

    with pytest.raises(ExecutionGateError, match="maximum size 65536 bytes"):
        load_plan_json(oversized, "approved execution plan")
