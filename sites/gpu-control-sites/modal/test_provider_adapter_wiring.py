"""Static lifecycle, resource and route-wiring contracts for provider adapters."""
from __future__ import annotations

import ast
from pathlib import Path

ADAPTER = Path(__file__).with_name("provider_adapter.py")


def test_slow_submission_uses_durable_idempotent_modal_spawn() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    submission = ADAPTER.with_name("provider_adapter_submission.py").read_text(encoding="utf-8")
    core = ADAPTER.with_name("provider_adapter_core.py").read_text(encoding="utf-8")
    runpod = ADAPTER.with_name("provider_adapter_runpod.py").read_text(encoding="utf-8")
    assert 'modal.Dict.from_name(PROVIDER_ADAPTER_SUBMISSION_STORE_NAME' in source
    assert "ProviderSubmissionLifecycle(" in source
    assert "submission_lifecycle.submit(owner, arguments)" in source
    assert "submission_lifecycle.observe(owner, verified_tool, arguments)" in source
    assert "skip_if_exists=True" in submission
    assert "skip_if_exists=True" in runpod
    assert "self._worker.spawn(owner, arguments)" in submission
    assert '"transport": "modal_spawn_v1"' in submission
    assert 'actual = {**actual, "runtime_seconds": runtime_seconds}' in submission
    assert "service.validate_submission(owner, arguments)" in submission
    assert '"state": "uncertain"' in submission
    assert 'reconcile_submission(run)' in submission
    assert 'record.get("state") == "claimed"' in submission
    assert 'provider_submit_worker_start_unknown' in submission
    assert 'provider_submit_worker_timeout' in submission
    assert "provider_submission_failure_state(failure_stage, code)" in submission
    assert "self._data_volume.commit()" in submission
    assert "def reconcile_submission(self, run" in core
    assert 'blocker="SUBMISSION_OUTCOME_UNCONFIRMED"' in core


def test_modal_provider_resources_match_the_documented_deployment_inventory() -> None:
    tree = ast.parse(ADAPTER.read_text(encoding="utf-8"))
    expected_declarations = {
        "PROVIDER_ADAPTER_DATA_VOLUME_NAME": ("gpu-control-provider-adapter-data", "Volume", True),
        "OWNER_TRAINING_SOURCE_VOLUME_NAME": ("gpu-control-owner-training-source", "Volume", True),
        "OWNER_TRAINING_CHECKPOINT_VOLUME_NAME": ("gpu-control-owner-training-checkpoints", "Volume", True),
        "PROVIDER_ADAPTER_NONCE_STORE_NAME": ("gpu-control-provider-adapter-nonces", "Dict", True),
        "PROVIDER_ADAPTER_SUBMISSION_STORE_NAME": ("gpu-control-provider-adapter-submissions", "Dict", True),
        "PROVIDER_WORKER_SECRET_NAME": ("gpu-control-worker", "Secret", None),
        "PROVIDER_ADAPTER_AUTH_SECRET_NAME": ("gpu-control-provider-adapter-auth", "Secret", None),
    }
    identity_path = ADAPTER.with_name("modal_resource_identity.py")
    identity_tree = ast.parse(identity_path.read_text(encoding="utf-8"))
    identities = {
        target.id: ast.literal_eval(node.value)
        for node in identity_tree.body
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
        for target in node.targets if isinstance(target, ast.Name)
    }
    assert {name: identities.get(name) for name in expected_declarations} == {
        name: value[0] for name, value in expected_declarations.items()
    }
    declarations = {kind: {} for kind in {value[1] for value in expected_declarations.values()}}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        factory = node.func.value
        if (node.func.attr != "from_name" or not isinstance(factory, ast.Attribute) or
                not isinstance(factory.value, ast.Name) or factory.value.id != "modal" or
                factory.attr not in declarations):
            continue
        assert node.args and isinstance(node.args[0], ast.Name)
        resource_name = identities[node.args[0].id]
        create_if_missing = next(
            (keyword.value.value for keyword in node.keywords
             if keyword.arg == "create_if_missing" and isinstance(keyword.value, ast.Constant)),
            None,
        )
        declarations[factory.attr][resource_name] = create_if_missing
    assert declarations == {
        kind: {value[0]: value[2] for value in expected_declarations.values() if value[1] == kind}
        for kind in declarations
    }

    attached_resources = {}
    for function in tree.body:
        if not isinstance(function, ast.FunctionDef):
            continue
        for decorator in function.decorator_list:
            if (not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or
                    decorator.func.attr != "function"):
                continue
            keywords = {keyword.arg: keyword.value for keyword in decorator.keywords}
            secrets = keywords.get("secrets")
            volumes = keywords.get("volumes")
            if isinstance(secrets, ast.List) and isinstance(volumes, ast.Dict):
                attached_resources[function.name] = {
                    "secrets": {value.id for value in secrets.elts if isinstance(value, ast.Name)},
                    "volumes": {
                        key.value: value.id for key, value in zip(volumes.keys, volumes.values)
                        if isinstance(key, ast.Constant) and isinstance(value, ast.Name)
                    },
                }
    assert attached_resources == {
        "provider_submit_worker": {
            "secrets": {"provider_secret", "adapter_auth_secret"},
            "volumes": {"/data": "data_volume"},
        },
        "provider_adapter_api": {
            "secrets": {"provider_secret", "adapter_auth_secret"},
            "volumes": {
                "/data": "data_volume",
                "/source-store": "custom_source_volume",
                "/checkpoint-store": "custom_checkpoint_volume",
            },
        },
    }

    inventory = ADAPTER.parents[3] / "docs" / "architecture" / "configuration-ownership.md"
    documented = inventory.read_text(encoding="utf-8")
    assert "App `gpu-control-provider-adapter`" in documented
    for kind, names in declarations.items():
        assert f"{kind}s" in documented
        for name, create_if_missing in names.items():
            assert f"`{name}`" in documented
            if create_if_missing is not None:
                assert f"`create_if_missing={create_if_missing}`" in documented


def test_runpod_relay_uses_signed_tool_path_and_one_use_claim() -> None:
    adapter_source = ADAPTER.read_text(encoding="utf-8")
    runpod_source = ADAPTER.with_name("provider_adapter_runpod.py").read_text(encoding="utf-8")
    assert '@api.post("/internal/runpod/v1/proxy")' not in adapter_source
    assert 'verified_tool == "runpod_queue_request"' in adapter_source
    assert "dispatch_runpod_operation(owner, arguments, submission_store)" in adapter_source
    assert 'claim_key = f"runpod:{run_id}"' in runpod_source
    assert "skip_if_exists=True" in runpod_source
    assert 'record.get("job_id") != job_id' in runpod_source
    assert '"owner_binding_sha256": submission_owner_binding(owner)' in runpod_source
    assert 'operation == "receipt"' in runpod_source


def test_runpod_adapter_uses_the_generated_provider_catalog_endpoint() -> None:
    source = ADAPTER.with_name("provider_adapter_runpod.py").read_text(encoding="utf-8")
    assert "from provider_catalog import PROVIDER_ROUTES" in source
    assert 'RUNPOD_ENDPOINT_ID = PROVIDER_ROUTES["runpod_gpu"]["endpoint_id"]' in source
    assert 'RUNPOD_ENDPOINT_ID = "wwlos460xbfw5q"' not in source


def test_custom_training_adapter_forwards_bounded_artifact_chunk_arguments() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    assert "from custom_training_tool_args import lifecycle_arguments" in source
    assert "custom_args = lifecycle_arguments(tool, arguments, plan=plan)" in source
