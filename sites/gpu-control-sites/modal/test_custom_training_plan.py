import json
from pathlib import Path

import pytest

from custom_training_plan import (
    OWNER_TRAINING_PROVIDER_RESOURCE_ID, _profile_integer, owner_training_admission_enabled,
    owner_training_profile_settings, owner_training_profile_status,
    validate_custom_plan, validate_output_paths,
)
from map_training_configuration import map_training_control_plane_sha


@pytest.fixture
def inputs():
    now = 1_800_000_000
    settings = {"image_id": "im-Abcdefgh1234", "gpu": "L4", "hourly_microusd": 400000,
                "staging_hourly_microusd": 200000,
                "quote_expires_at": now + 600, "max_runtime_seconds": 600,
                "max_cost_ceiling_microusd": 250000, "monthly_microusd": 30000000,
                "control_plane_sha": "1" * 40, "now": now}
    manifest = {"schema_version": 1, "task": "train", "entrypoint": "train.py",
                "dependencies_lock": "requirements.lock", "gpu_profiles": ["L4"],
                "outputs": ["checkpoints", "metrics.json"],
                "python_version": "3.12"}
    plan = {"execution_kind": "owner_selected_python", "run_id": "a" * 32,
            "registration_id": "b" * 32, "execution_spec_id": "c" * 32,
            "repository": "owner/project", "commit": "d" * 40, "command": ["python", "train.py"],
            "manifest": manifest,
            "manifest_sha256": "e" * 64, "lock_sha256": "f" * 64, "dependencies_lock": "requirements.lock",
            "image_id": settings["image_id"], "image_digest": settings["image_id"],
            "provider": "modal", "provider_resource_id": OWNER_TRAINING_PROVIDER_RESOURCE_ID,
            "gpu": "L4", "gpu_count": 1, "runtime_seconds": 120,
            "max_cost_microusd": 100000, "hourly_microusd": 400000, "quote_expires_at": now + 600,
            "estimated_cost_microusd": 70371, "monthly_budget_microusd": 30000000, "task": "train",
            "staging_hourly_microusd": 200000, "staging_runtime_seconds": 300,
            "staging_cpu_cores": 1, "staging_memory_mib": 1024, "control_plane_sha": "1" * 40}
    settings.update(manifest=manifest, lock_sha256="f" * 64)
    return plan, settings


def test_accepts_only_current_configured_plan(inputs):
    plan, settings = inputs
    validate_custom_plan(plan, **settings)
    for changed in ({"image_id": "im-Other12345"}, {"gpu_count": True}):
        with pytest.raises(ValueError, match="training_profile_mismatch"):
            validate_custom_plan({**plan, **changed}, **settings)
    with pytest.raises(ValueError, match="training_manifest_mismatch"):
        validate_custom_plan({**plan, "gpu": "T4"}, **settings)


def test_refuses_stale_or_caller_supplied_price_and_low_budget(inputs):
    plan, settings = inputs
    for changed in ({"hourly_microusd": 1}, {"quote_expires_at": settings["now"]}):
        with pytest.raises(ValueError, match="training_quote_invalid"):
            validate_custom_plan({**plan, **changed}, **settings)
    with pytest.raises(ValueError, match="training_budget_invalid"):
        validate_custom_plan({**plan, "max_cost_microusd": 1}, **settings)
    with pytest.raises(ValueError, match="training_quote_invalid"):
        validate_custom_plan(plan, **{**settings, "now": settings["quote_expires_at"]})


def test_rejects_untrusted_source_and_malformed_commands(inputs):
    plan, settings = inputs
    with pytest.raises(ValueError, match="invalid_source"):
        validate_custom_plan({**plan, "repository": "../outside"}, **settings)
    with pytest.raises(ValueError, match="invalid_command"):
        validate_custom_plan({**plan, "command": ["python\x00bad"]}, **settings)
    for command in (["bash", "-c", "python train.py"], ["python", "../outside.py"],
                    ["python", "train.py", "--unreviewed"]):
        with pytest.raises(ValueError, match="invalid_command"):
            validate_custom_plan({**plan, "command": command}, **settings)


def test_output_manifest_only_allows_bounded_declared_artifact_paths():
    assert validate_output_paths(["checkpoints", "metrics.json", "artifacts/eval/results.csv"]) == [
        "artifacts/eval/results.csv"]
    for outputs in (["checkpoints", "metrics.json", "artifacts/../secret"],
                    ["checkpoints", "metrics.json", "artifacts/*.csv"],
                    ["checkpoints", "metrics.json", "private.txt"],
                    ["checkpoints", "metrics.json", "artifacts/x", "artifacts/x"]):
        with pytest.raises(ValueError, match="training_manifest_mismatch"):
            validate_output_paths(outputs)


def test_owner_training_readiness_reports_only_current_bounded_profile_state():
    contract_path = Path(__file__).resolve().parents[1] / "contracts" / "owner-training-profile-cases.json"
    contract = json.loads(contract_path.read_text())
    assert contract["schema_version"] == 1
    for case in contract["cases"]:
        result = owner_training_profile_status(case["config"], admission_enabled=True, now=contract["now"])
        assert result["profile_configured"] is case["profile_configured"], case["name"]
    config = contract["cases"][0]["config"]
    assert owner_training_profile_status(config, admission_enabled=True, now=contract["now"]) == {
        "profile_configured": True, "control_plane_configured": True,
        "admission_enabled": True, "profile_fingerprint": contract["expected_fingerprint"],
        "ready": True, "blocker": None}
    assert owner_training_profile_status(config, admission_enabled=False, now=contract["now"]) == {
        "profile_configured": True, "control_plane_configured": True,
        "admission_enabled": False, "profile_fingerprint": contract["expected_fingerprint"], "ready": False,
        "blocker": "OWNER_TRAINING_ADMISSION_DISABLED"}
    assert owner_training_profile_status({**config, "control_plane_sha": "bad"},
        admission_enabled=True, now=contract["now"])["blocker"] == "TRAINING_AUTHORIZATION_NOT_CONFIGURED"
    malformed_environment = {
        "OWNER_TRAINING_RUNTIME_IMAGE_ID": config["image_id"],
        "OWNER_TRAINING_HOURLY_MICROUSD": "400000.0",
        "OWNER_TRAINING_STAGING_HOURLY_MICROUSD": "200000",
        "OWNER_TRAINING_QUOTE_EXPIRES_AT": str(config["quote_expires_at"]),
        "OWNER_TRAINING_MAX_RUNTIME_SECONDS": "600",
        "OWNER_TRAINING_MAX_COST_MICROUSD": "250000",
        "OWNER_TRAINING_MONTHLY_MICROUSD": "30000000",
        "MAP_TRAINING_CONTROL_PLANE_SHA": config["control_plane_sha"],
    }
    malformed_settings = owner_training_profile_settings(
        malformed_environment,
        control_plane_sha=map_training_control_plane_sha(malformed_environment))
    assert malformed_settings["hourly_microusd"] is None
    assert owner_training_profile_status(malformed_settings, admission_enabled=True,
        now=contract["now"])["blocker"] == "OWNER_TRAINING_PROFILE_NOT_CONFIGURED"


def test_owner_training_admission_parser_requires_literal_true():
    assert owner_training_admission_enabled({"OWNER_TRAINING_ADMISSION_ENABLED": "true"}) is True
    for value in (None, "", "TRUE", "1", "yes", True):
        assert owner_training_admission_enabled({"OWNER_TRAINING_ADMISSION_ENABLED": value}) is False
    assert owner_training_admission_enabled({}) is False


def test_owner_training_profile_integer_uses_one_bounded_decimal_rule():
    assert _profile_integer("0") == 0
    assert _profile_integer("123456789012") == 123456789012
    for value in ("", "00", "01", "-1", "+1", "1.0", "1e0", "1234567890123", 1, True):
        assert _profile_integer(value) is None
    assert _profile_integer(123, accept_integer=True) == 123
    assert _profile_integer(True, accept_integer=True) is None


def test_owner_training_provider_identity_owns_modal_app_name():
    module_dir = Path(__file__).parent
    plan_source = (module_dir / "custom_training_plan.py").read_text(encoding="utf-8")
    identity_source = (module_dir / "modal_resource_identity.py").read_text(encoding="utf-8")
    adapter_source = (module_dir / "provider_adapter.py").read_text(encoding="utf-8")
    assert OWNER_TRAINING_PROVIDER_RESOURCE_ID == "gpu-control-provider-adapter/owner_training"
    assert '"gpu-control-provider-adapter/owner_training"' in identity_source
    assert "from modal_resource_identity import OWNER_TRAINING_PROVIDER_RESOURCE_ID" in plan_source
    assert '"gpu-control-provider-adapter/owner_training"' not in plan_source
    assert "APP_NAME = OWNER_TRAINING_APP_NAME" in adapter_source
    assert "app = modal.App(APP_NAME)" in adapter_source
    assert "modal.Sandbox.from_name(APP_NAME" in adapter_source
