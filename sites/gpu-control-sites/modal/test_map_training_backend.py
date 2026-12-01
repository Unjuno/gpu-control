from types import SimpleNamespace
import time

import modal
import pytest

from map_training_backend import MapTrainingBackend, dispatch_training_tool
from map_training_configuration import (
    MAP_CHECKPOINT_READER_FUNCTION_NAME, MAP_CHECKPOINT_VOLUME_NAME,
    MAP_CORPUS_VOLUME_NAME, MAP_TRAINING_APP_NAME,
    MAP_TRAINING_FUNCTION_NAME, MAP_TRAINING_PROVIDER_RESOURCE_ID,
    map_training_admission_enabled, map_training_control_plane_sha,
    map_image_source_sha, map_training_profile_settings,
)


class Store(dict):
    def put(self, key, value, *, skip_if_exists=False):
        if skip_if_exists and key in self:
            return False
        self[key] = value
        return True


@pytest.mark.parametrize("native_image", [False, True])
def test_provider_rejects_bad_profile_before_claim_and_spawns_once(monkeypatch, native_image):
    source_sha = "a" * 40
    digest = "im-Abcdefgh1234" if native_image else "sha256:" + "b" * 64
    monkeypatch.delenv("MAP_TRAINING_MODAL_IMAGE_ID", raising=False)
    run_id = "c" * 32
    expires = int(time.time()) + 7 * 86400
    settings = {
        "SOURCE_SHA": source_sha, "IMAGE_DIGEST": digest, "RUNTIME_SECONDS": "120",
        "HOURLY_MICROUSD": "400000", "QUOTE_EXPIRES_AT": str(expires),
        "CONTROL_PLANE_SHA": "e" * 40,
    }
    for key, value in settings.items():
        monkeypatch.setenv("MAP_TRAINING_" + key, value)
    if native_image:
        monkeypatch.setenv("MAP_TRAINING_MODAL_IMAGE_ID", digest)
    plan = {"run_id": run_id, "repository": "unjuno/model-as-a-paper", "commit": source_sha,
            "image_digest": digest, "gpu": "L4", "gpu_count": 1, "runtime_seconds": 120,
            "max_cost_microusd": 100000, "hourly_microusd": 400000, "quote_expires_at": expires,
            "dataset": "papers", "run_name": "map44m", "steps": 100000,
            "provider": "modal", "provider_resource_id": "gpu-control-map-training/train_map"}
    starts = []

    def spawn(value):
        starts.append(value)
        return SimpleNamespace(object_id="fc-abcdefgh")

    backend = MapTrainingBackend(function_lookup=lambda: SimpleNamespace(spawn=spawn))
    store = Store()
    now = int(time.time())
    fingerprint = "d" * 64
    authorization = {"authorization_id": "f" * 32,
        "authorization_source": "site_owner_plan_confirmation", "authorization_reference": "a" * 64,
        "decision_record_id": f"training-plan:{run_id}:{fingerprint}", "authorized_by": "owner",
        "control_plane_sha": "e" * 40, "target_repository": plan["repository"],
        "target_sha": plan["commit"], "image_digest": plan["image_digest"], "provider": plan["provider"],
        "provider_resource_id": plan["provider_resource_id"], "gpu_count": plan["gpu_count"],
        "runtime_seconds": plan["runtime_seconds"], "max_cost_microusd": plan["max_cost_microusd"],
        "authorized_at": now, "expires_at": now + 60, "owner": "owner", "run_id": run_id,
        "plan_fingerprint": fingerprint}
    args = {"run_id": run_id, "plan_fingerprint": fingerprint, "plan": plan,
            "authorization": authorization, "authorization_expires_at": authorization["expires_at"]}
    with pytest.raises(ValueError, match="training_quote_invalid"):
        dispatch_training_tool(store, backend, "owner", "training_submit",
                               {**args, "plan": {**plan, "hourly_microusd": 1}},
                               admission_enabled=True)
    for invalid in ({"dataset": "../papers"}, {"run_name": "../run"}, {"steps": 0}):
        with pytest.raises(ValueError, match="training_parameters_invalid"):
            dispatch_training_tool(store, backend, "owner", "training_submit",
                                   {**args, "plan": {**plan, **invalid}},
                                   admission_enabled=True)
    expired = {**args, "authorization": {**authorization, "expires_at": now - 1},
               "authorization_expires_at": now - 1}
    assert dispatch_training_tool(store, backend, "owner", "training_submit", expired,
                                  admission_enabled=True) == {
        "state": "blocked", "reason": "TRAINING_AUTHORIZATION_EXPIRED",
    }
    assert not store and not starts
    for invalid in (
        {**authorization, "authorized_by": "other-owner"},
        {**authorization, "control_plane_sha": "f" * 40},
        {**authorization, "max_cost_microusd": 1000000},
        {**authorization, "provider_resource_id": "another-function"},
    ):
        with pytest.raises(ValueError, match="training_authorization_invalid"):
            dispatch_training_tool(store, backend, "owner", "training_submit",
                                   {**args, "authorization": invalid}, admission_enabled=True)
    assert not store and not starts
    over_budget_plan = {**plan, "max_cost_microusd": 250001}
    over_budget_authorization = {**authorization, "max_cost_microusd": 250001}
    with pytest.raises(ValueError, match="training_budget_invalid"):
        dispatch_training_tool(store, backend, "owner", "training_submit",
                              {**args, "plan": over_budget_plan,
                               "authorization": over_budget_authorization}, admission_enabled=True)
    over_runtime_plan = {**plan, "runtime_seconds": 121}
    over_runtime_authorization = {**authorization, "runtime_seconds": 121}
    with pytest.raises(ValueError, match="training_budget_invalid"):
        dispatch_training_tool(store, backend, "owner", "training_submit",
                              {**args, "plan": over_runtime_plan,
                               "authorization": over_runtime_authorization}, admission_enabled=True)
    assert not store and not starts
    for _ in range(2):
        assert dispatch_training_tool(store, backend, "owner", "training_submit", args,
                                      admission_enabled=True) == {"state": "running"}
    assert starts == [plan]
    mcp_store = Store()
    mcp_authorization = {**authorization, "authorization_source": "chatgpt_mcp_write_confirmation"}
    mcp_args = {**args, "authorization": mcp_authorization}
    assert dispatch_training_tool(mcp_store, backend, "owner", "training_submit", mcp_args,
                                  admission_enabled=True) == {"state": "running"}
    assert len(starts) == 2
    with pytest.raises(ValueError, match="training_run_identity_mismatch"):
        dispatch_training_tool(store, backend, "other", "training_status", args,
                               admission_enabled=True)


@pytest.mark.parametrize("poll_timeout", [TimeoutError, modal.exception.TimeoutError])
@pytest.mark.parametrize("failure_code", ["TRAINING_RUNTIME_LIMIT", "TRAINING_WORKLOAD_FAILURE"])
def test_provider_failure_becomes_terminal(poll_timeout, failure_code):
    run_id = "c" * 32
    fingerprint = "d" * 64
    store = Store({f"map-training:{run_id}": {
        "owner": "owner", "fingerprint": fingerprint, "plan": {"run_id": run_id},
        "state": "running", "call_id": "fc-abcdefgh",
    }})
    calls = []

    def get(*, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            raise poll_timeout()
        if failure_code == "TRAINING_RUNTIME_LIMIT":
            raise modal.exception.FunctionTimeoutError("provider details")
        return {"run_id": run_id, "failure_code": failure_code}

    backend = MapTrainingBackend(call_lookup=lambda _: SimpleNamespace(get=get))
    args = {"run_id": run_id, "plan_fingerprint": fingerprint}

    def status():
        return dispatch_training_tool(store, backend, "owner", "training_status", args,
                                      admission_enabled=False)

    assert status() == {"state": "running"}
    for _ in range(2):
        assert status() == {"state": "failed", "failure_code": failure_code,
                            "cleanup_state": "confirmed"}
    assert calls == [0, 0]


def test_cancel_request_is_retained_until_provider_reports_terminal():
    run_id = "c" * 32
    fingerprint = "d" * 64
    store = Store({f"map-training:{run_id}": {
        "owner": "owner", "fingerprint": fingerprint, "plan": {},
        "state": "running", "call_id": "fc-abcdefgh",
    }})
    cancellations = []
    observations = iter([{"state": "running"},
                         {"state": "cancelled", "cleanup_state": "confirmed"}])

    def cancel(call_id):
        cancellations.append(call_id)
        return {"state": "cancel_requested"}

    backend = SimpleNamespace(cancel=cancel, inspect=lambda *_: next(observations))
    args = {"run_id": run_id, "plan_fingerprint": fingerprint}

    def call(tool):
        return dispatch_training_tool(store, backend, "owner", tool, args,
                                      admission_enabled=False)

    assert call("training_cancel") == {"state": "cancel_requested"}
    assert call("training_cancel") == {"state": "cancel_requested"}
    assert call("training_status") == {"state": "cancel_requested"}
    assert call("training_status") == {"state": "cancelled", "cleanup_state": "confirmed"}
    assert cancellations == ["fc-abcdefgh"]


def test_timed_out_run_can_recover_a_checkpoint_without_relabeling_the_run():
    run_id = "c" * 32
    fingerprint = "d" * 64
    failure = {"state": "failed", "failure_code": "TRAINING_RUNTIME_LIMIT"}
    store = Store({f"map-training:{run_id}": {
        "owner": "owner", "fingerprint": fingerprint, "plan": {},
        "state": "failed", "call_id": "fc-abcdefgh", "terminal_result": failure,
    }})
    recovered = {"filename": "step-000000100-123abcde.pt", "size_bytes": 2, "sha256": "a" * 64}
    recoveries = []

    def recover(value):
        recoveries.append(value)
        return recovered

    backend = SimpleNamespace(recover_checkpoint=recover,
                              checkpoint=lambda *args: {"offset": args[-2]},
                              checkpoint_download=lambda run_id, manifest: {"path": f"/{run_id}/{manifest['filename']}"})
    args = {"run_id": run_id, "plan_fingerprint": fingerprint, "offset": 0, "max_bytes": 1}

    def tool(name):
        return dispatch_training_tool(store, backend, "owner", name, args, admission_enabled=False)

    for _ in range(2):
        assert tool("training_checkpoint") == {"state": "succeeded", "checkpoint_chunk": {"offset": 0}}
    assert tool("training_status") == {
        **failure, "checkpoint": recovered,
        "checkpoint_download": {"path": f"/{run_id}/{recovered['filename']}"},
    }
    assert recoveries == [run_id]


def test_gpu_job_leaves_time_to_finalize_checkpoint(monkeypatch, tmp_path):
    import map_training_job as job

    monkeypatch.setattr(job, "validate_map_plan", lambda *args, **kwargs:
                        ("a" * 32, 120, 250000, 1100000, "papers", "test-run", 5))
    monkeypatch.setattr(job, "checkpoint_manifest", lambda *_: {"size_bytes": 1})

    def train(_config, _corpus, output, *, device, seconds, steps, **_):
        assert device == "cuda"
        assert seconds == 75
        assert steps == 5
        output.mkdir()
        return {"device": "cuda:0", "steps": 5}

    corpus = tmp_path / "corpus"
    (corpus / "papers").mkdir(parents=True)
    runs = tmp_path / "runs"
    runs.mkdir()
    commits = []
    result = job.run_map_training(
        {"dataset": "papers", "run_name": "test-run", "steps": 5},
        source_sha="a" * 40, image_digest="im-Abcdefgh1234",
        hourly_microusd=1100000, quote_expires_at=0, config={},
        corpus_dir=corpus, runs_dir=runs, commit_volume=lambda: commits.append("commit"), train=train,
    )
    assert result["gpu_used"] and result["steps"] == 5
    assert result["dataset"] == "papers" and result["run_name"] == "test-run"
    assert (runs / ("a" * 32 + ".gpu-control-run.json")).exists()
    assert commits == ["commit", "commit"]
    assert result["checkpoint"] == {"size_bytes": 1}


def test_modal_app_passes_volume_root_for_selected_dataset():
    from pathlib import Path

    source = Path(__file__).with_name("map_training_app.py").read_text(encoding="utf-8")
    assert 'corpus_dir=Path("/corpus")' in source
    assert "map_training_profile_settings()" in source


def test_map_checkpoint_volume_name_has_one_configuration_owner():
    from pathlib import Path
    import map_training_configuration as configuration

    module_dir = Path(__file__).parent
    assert configuration.MAP_CHECKPOINT_VOLUME_NAME == "gpu-control-map-checkpoints"
    for filename in ("map_training_app.py", "map_training_backend.py"):
        source = (module_dir / filename).read_text(encoding="utf-8")
        assert "MAP_CHECKPOINT_VOLUME_NAME" in source
        assert '"gpu-control-map-checkpoints"' not in source


def test_map_deployment_volumes_match_the_configuration_inventory():
    import ast
    from pathlib import Path

    module_dir = Path(__file__).parent
    app_source = (module_dir / "map_training_app.py").read_text(encoding="utf-8")
    tree = ast.parse(app_source)
    declared_volumes = {}
    for node in ast.walk(tree):
        if (not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or
                node.func.attr != "from_name" or not isinstance(node.func.value, ast.Attribute) or
                node.func.value.attr != "Volume"):
            continue
        assert node.args and isinstance(node.args[0], ast.Name)
        create_if_missing = next(
            (keyword.value.value for keyword in node.keywords
             if keyword.arg == "create_if_missing" and isinstance(keyword.value, ast.Constant)),
            None,
        )
        declared_volumes[node.args[0].id] = create_if_missing
    assert declared_volumes == {
        "MAP_CORPUS_VOLUME_NAME": False,
        "MAP_CHECKPOINT_VOLUME_NAME": False,
    }
    assert MAP_CORPUS_VOLUME_NAME == "gpu-control-map-corpus"
    assert MAP_CHECKPOINT_VOLUME_NAME == "gpu-control-map-checkpoints"
    assert '"gpu-control-map-corpus"' not in app_source

    inventory = module_dir.parents[2] / "docs" / "architecture" / "configuration-ownership.md"
    documented = inventory.read_text(encoding="utf-8")
    for name in (MAP_CORPUS_VOLUME_NAME, MAP_CHECKPOINT_VOLUME_NAME):
        assert f"`{name}`" in documented
    assert "Both Volumes use `create_if_missing=False`" in documented


def test_map_provider_identity_has_one_configuration_owner():
    import ast
    from pathlib import Path

    module_dir = Path(__file__).parent
    app_source = (module_dir / "map_training_app.py").read_text(encoding="utf-8")
    backend_source = (module_dir / "map_training_backend.py").read_text(encoding="utf-8")
    job_source = (module_dir / "map_training_job.py").read_text(encoding="utf-8")
    assert MAP_TRAINING_APP_NAME == "gpu-control-map-training"
    assert MAP_TRAINING_FUNCTION_NAME == "train_map"
    assert MAP_CHECKPOINT_READER_FUNCTION_NAME == "read_map_checkpoint"
    assert MAP_TRAINING_PROVIDER_RESOURCE_ID == "gpu-control-map-training/train_map"
    assert "modal.App(MAP_TRAINING_APP_NAME)" in app_source
    app_functions = {node.name for node in ast.walk(ast.parse(app_source)) if isinstance(node, ast.FunctionDef)}
    assert {MAP_TRAINING_FUNCTION_NAME, MAP_CHECKPOINT_READER_FUNCTION_NAME} <= app_functions
    for source in (backend_source, job_source):
        assert '"gpu-control-map-training"' not in source
        assert '"train_map"' not in source
    assert '"read_map_checkpoint"' not in backend_source


def test_map_training_profile_is_shared_and_rejects_invalid_settings():
    profile = {
        "MAP_TRAINING_SOURCE_SHA": "a" * 40,
        "MAP_TRAINING_IMAGE_DIGEST": "sha256:" + "b" * 64,
        "MAP_TRAINING_RUNTIME_SECONDS": "120",
        "MAP_TRAINING_HOURLY_MICROUSD": "400000",
        "MAP_TRAINING_QUOTE_EXPIRES_AT": "1800000000",
    }
    assert map_training_profile_settings(profile) == {
        "source_sha": "a" * 40, "image_id": None, "image_digest": "sha256:" + "b" * 64,
        "runtime_seconds": 120, "hourly_microusd": 400000, "quote_expires_at": 1800000000,
        "runtime_environment": profile,
    }
    for invalid in (
        {**profile, "MAP_TRAINING_RUNTIME_SECONDS": "121"},
        {**profile, "MAP_TRAINING_SOURCE_SHA": "latest"},
        {**profile, "MAP_TRAINING_IMAGE_DIGEST": "mutable:tag"},
        {key: value for key, value in profile.items() if key != "MAP_TRAINING_HOURLY_MICROUSD"},
    ):
        with pytest.raises(ValueError, match="map_training_profile_invalid"):
            map_training_profile_settings(invalid)


def test_map_control_plane_and_admission_configuration_fail_closed():
    assert map_training_admission_enabled({"MAP_TRAINING_ADMISSION_ENABLED": "true"}) is True
    for value in (None, "", "TRUE", "1", "yes", True):
        assert map_training_admission_enabled({"MAP_TRAINING_ADMISSION_ENABLED": value}) is False
    assert map_training_admission_enabled({}) is False

    assert map_training_control_plane_sha({"MAP_TRAINING_CONTROL_PLANE_SHA": "a" * 40}) == "a" * 40
    for value in (None, "", "A" * 40, "f" * 39, "f" * 41, 123):
        assert map_training_control_plane_sha({"MAP_TRAINING_CONTROL_PLANE_SHA": value}) == ""
    assert map_training_control_plane_sha({}) == ""


def test_map_image_source_revision_is_canonical_and_fail_closed():
    source_sha = "a" * 40
    assert map_image_source_sha({"MAP_IMAGE_SOURCE_SHA": source_sha}) == source_sha
    for value in ("", "A" * 40, "g" * 40, "a" * 39, "a" * 41, None):
        assert map_image_source_sha({"MAP_IMAGE_SOURCE_SHA": value}) == ""
    assert map_image_source_sha({}) == ""
