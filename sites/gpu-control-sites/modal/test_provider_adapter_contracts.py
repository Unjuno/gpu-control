"""Cross-runtime provider adapter contract conformance tests."""
from __future__ import annotations

import ast
import copy
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from _provider_adapter_test_support import FakeBackend
from provider_adapter_contract import (
    AdapterError, KAGGLE_WORKLOAD, REPOSITORY, SOURCE_SHA, canonical, prepare,
)
from provider_adapter_core import ProviderAdapter


def test_modal_canonical_json_matches_shared_cross_runtime_byte_vectors():
    vectors_path = Path(__file__).parents[1] / "contracts" / "canonical-json-vectors.json"
    vectors = json.loads(vectors_path.read_text(encoding="utf-8"))
    for vector in vectors:
        assert canonical(vector["value"]).decode("utf-8") == vector["canonical"], vector["name"]


def test_modal_prepare_validation_matches_shared_cross_runtime_cases():
    from provider_adapter_contract import _validate_prepare

    contracts = Path(__file__).parents[1] / "contracts"
    cases = json.loads((contracts / "provider-adapter-prepare-cases.json").read_text(encoding="utf-8"))
    artifacts = Path(__file__).parents[1]
    workload_registry = json.loads((artifacts / "workloads" / "registry.json").read_text(encoding="utf-8"))
    workload_profiles = workload_registry["workloads"]
    for case in cases:
        profile = dict(workload_profiles[case["profile"]])
        if "source_id" in profile:
            source = workload_registry["sources"][profile.pop("source_id")]
            profile.update(repository=source["repository"], source_sha=source["commit_sha"])
        parameters = {}
        if case["profile"] == "huggingface_evaluation":
            parameters = {
                "artifact_repo_id": profile["artifact_repository"],
                "artifact_revision": "b" * 40,
                "artifact_path": f"runs/{'c' * 32}/orbitune-output.zip",
                "artifact_sha256": "d" * 64,
            }
        arguments = {
            "workload": profile["id"], "repository": profile["repository"],
            "commit": profile["source_sha"], "parameters": parameters,
            "runtime_seconds": min(30, profile["runtime_seconds"]),
            "max_cost_usd": "0", "idempotency_key": "shared-contract-case-01",
            **case.get("overrides", {}),
        }
        if case["valid"]:
            assert _validate_prepare(arguments) == arguments, case["name"]
        else:
            with pytest.raises(AdapterError):
                _validate_prepare(arguments)


def test_modal_approved_plan_fields_match_shared_contract():
    from provider_adapter_contract import _fingerprint, validate_submission
    from provider_adapter_plan_contract import (
        PROVIDER_ADAPTER_PLAN_FIELDS, PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION,
    )

    contracts = Path(__file__).parents[1] / "contracts"
    contract = json.loads((contracts / "provider-adapter-plan.json").read_text())
    cases = json.loads((contracts / "provider-adapter-plan-cases.json").read_text())
    assert PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION == contract["schema_version"]
    assert list(PROVIDER_ADAPTER_PLAN_FIELDS) == contract["fields"]
    owner = "test-owner"
    baseline = prepare(owner, {
        "workload": KAGGLE_WORKLOAD, "repository": REPOSITORY, "commit": SOURCE_SHA,
        "parameters": {}, "runtime_seconds": 30, "max_cost_usd": "0",
        "idempotency_key": "shared-contract-case-01",
    })["approved_plan"]
    for item in cases:
        plan = copy.deepcopy(baseline)
        for mutation in item["mutations"]:
            operation, field = mutation["op"], mutation["field"]
            if operation in {"add", "set"}:
                plan[field] = mutation["value"]
            elif operation == "remove":
                plan.pop(field)
            else:
                raise AssertionError(f"unknown plan contract mutation: {operation}")
        arguments = {
            "run_id": "e" * 32, "plan_fingerprint": _fingerprint(plan), "approved_plan": plan,
            "authorization": {"authorization_id": "f" * 32, "source": "chatgpt_mcp_write_confirmation",
                "authorized_at": 900, "expires_at": 1100},
        }
        if item["valid"]:
            assert validate_submission(owner, arguments, now=1000)["plan"] == plan, item["name"]
        else:
            with pytest.raises(AdapterError):
                validate_submission(owner, arguments, now=1000)


def test_modal_provider_artifact_contract_binding_matches_the_authoritative_fixture():
    from provider_runtime.artifact_contract import (
        PROVIDER_ARTIFACT_ID, PROVIDER_ARTIFACT_PARAMETER_FIELDS,
        PROVIDER_ARTIFACT_PATH_PATTERN, PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN,
        PROVIDER_ARTIFACT_REVISION_PATTERN, PROVIDER_ARTIFACT_SHA256_PATTERN,
        provider_artifact_path,
    )

    contract = json.loads((Path(__file__).parents[1] / "contracts" /
        "provider-artifact-reference.json").read_text(encoding="utf-8"))
    assert PROVIDER_ARTIFACT_PARAMETER_FIELDS == tuple(contract["parameter_fields"])
    assert PROVIDER_ARTIFACT_ID == contract["artifact_id"]
    assert provider_artifact_path("a" * (contract["run_id_hex_bytes"] * 2)) == (
        f"{contract['path_prefix']}/{'a' * (contract['run_id_hex_bytes'] * 2)}/{contract['artifact_id']}"
    )
    namespace_name = json.loads((Path(__file__).parents[1] / "contracts" /
        "namespace-name.json").read_text(encoding="utf-8"))
    assert PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN == (
        rf"^(?:{namespace_name['body_pattern']})(?![\s\S])")
    exact_end = r"(?![\s\S])"
    artifact_pattern_id = re.escape(contract["artifact_id"]).replace(r"\-", "-")
    assert PROVIDER_ARTIFACT_REVISION_PATTERN == (
        rf"^(?:[0-9a-f]{{{contract['revision_hex_bytes'] * 2}}}){exact_end}")
    assert PROVIDER_ARTIFACT_PATH_PATTERN == (
        rf"^(?:{re.escape(contract['path_prefix'])}/[0-9a-f]{{{contract['run_id_hex_bytes'] * 2}}}/"
        rf"{artifact_pattern_id}){exact_end}")
    assert PROVIDER_ARTIFACT_SHA256_PATTERN == (
        rf"^(?:[0-9a-f]{{{contract['sha256_hex_bytes'] * 2}}}){exact_end}")


def test_gateway_manifests_and_pinned_space_bundle_bind_the_shared_artifact_contract():
    from provider_runtime.artifact_contract import (
        PROVIDER_ARTIFACT_PARAMETER_FIELDS, PROVIDER_ARTIFACT_PATH_PATTERN,
        PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN, PROVIDER_ARTIFACT_REVISION_PATTERN,
        PROVIDER_ARTIFACT_SHA256_PATTERN,
    )

    repository_root = Path(__file__).resolve().parents[3]
    schema_patterns = {
        "artifact_repo_id": PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN,
        "artifact_revision": PROVIDER_ARTIFACT_REVISION_PATTERN,
        "artifact_path": PROVIDER_ARTIFACT_PATH_PATTERN,
        "artifact_sha256": PROVIDER_ARTIFACT_SHA256_PATTERN,
    }
    for relative_path in (
        "gateway/deploy/workloads.json",
        "gateway/examples/kaggle-hf-workloads.template.json",
    ):
        registry = json.loads((repository_root / relative_path).read_text(encoding="utf-8"))
        schema = registry["orbitune-zero-gpu-eval-v1"]["parameter_schema"]
        assert set(schema["required"]) == set(PROVIDER_ARTIFACT_PARAMETER_FIELDS)
        assert {name: field["pattern"] for name, field in schema["properties"].items()} == schema_patterns

    space_app = repository_root / "sites/gpu-control-sites/modal/provider_runtime/workloads/orbitune-zero-gpu-eval/app.py"
    tree = ast.parse(space_app.read_text(encoding="utf-8"), filename=str(space_app))
    space_patterns = {}
    space_fields = None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        names = {target.id for target in node.targets if isinstance(target, ast.Name)}
        if names & {"REVISION_RE", "PATH_RE", "SHA256_RE"}:
            assert isinstance(node.value, ast.Call) and node.value.args
            pattern = ast.literal_eval(node.value.args[0])
            for name in names & {"REVISION_RE", "PATH_RE", "SHA256_RE"}:
                space_patterns[name] = pattern
        if "expected" in names and isinstance(node.value, ast.Set):
            candidate = {ast.literal_eval(item) for item in node.value.elts}
            if "artifact_repo_id" in candidate:
                space_fields = candidate

    assert space_fields == set(PROVIDER_ARTIFACT_PARAMETER_FIELDS)
    comparisons = (
        ("REVISION_RE", PROVIDER_ARTIFACT_REVISION_PATTERN,
         ["a" * 40, "A" * 40, "a" * 39, "a" * 40 + "\n"]),
        ("PATH_RE", PROVIDER_ARTIFACT_PATH_PATTERN,
         ["runs/" + "a" * 32 + "/orbitune-output.zip", "runs/" + "A" * 32 + "/orbitune-output.zip",
          "runs/../" + "a" * 32 + "/orbitune-output.zip", "runs/" + "a" * 32 + "/orbitune-output.zip\n"]),
        ("SHA256_RE", PROVIDER_ARTIFACT_SHA256_PATTERN,
         ["a" * 64, "A" * 64, "a" * 63, "a" * 64 + "\n"]),
    )
    for name, canonical_pattern, values in comparisons:
        assert name in space_patterns
        for value in values:
            assert bool(re.fullmatch(space_patterns[name], value)) == bool(re.fullmatch(canonical_pattern, value))


def test_modal_provider_lifecycle_contract_binds_state_cleanup_and_run_identity():
    from mcp_result_contract import MCP_RESULT_STATUSES
    from provider_adapter_contract import AdapterError
    from provider_runtime.provider_lifecycle_contract import (
        PUBLIC_CLEANUP_STATES, PUBLIC_NONTERMINAL_STATES, PUBLIC_RUN_STATES, PUBLIC_TERMINAL_STATES,
        PROVIDER_ADAPTER_RUN_STATES, PROVIDER_NONTERMINAL_STATES, PROVIDER_OBSERVATION_STATES,
        PROVIDER_TERMINAL_STATES,
    )

    contract = json.loads((Path(__file__).parents[1] / "contracts" / "provider-lifecycle-states.json").read_text(encoding="utf-8"))
    assert list(PUBLIC_RUN_STATES) == contract["public_run_states"]
    assert list(PUBLIC_TERMINAL_STATES) == contract["public_terminal_states"]
    assert list(PUBLIC_NONTERMINAL_STATES) == contract["public_nonterminal_states"]
    assert set(PUBLIC_TERMINAL_STATES).isdisjoint(PUBLIC_NONTERMINAL_STATES)
    assert set(PUBLIC_TERMINAL_STATES) | set(PUBLIC_NONTERMINAL_STATES) == set(PUBLIC_RUN_STATES)
    assert list(PROVIDER_OBSERVATION_STATES) == contract["provider_observation_states"]
    assert list(PROVIDER_ADAPTER_RUN_STATES) == contract["provider_adapter_run_states"]
    assert list(PROVIDER_TERMINAL_STATES) == contract["provider_terminal_states"]
    assert list(PROVIDER_NONTERMINAL_STATES) == contract["provider_nonterminal_states"]
    assert set(PROVIDER_OBSERVATION_STATES).issubset(contract["public_run_states"])
    assert list(PUBLIC_CLEANUP_STATES) == contract["public_cleanup_states"]
    backend = FakeBackend("kaggle")
    adapter = ProviderAdapter(backend, None)
    for state in PROVIDER_OBSERVATION_STATES:
        backend.observation = SimpleNamespace(state=state, result=None)
        observed = adapter.invoke("owner-1", "experiment_status", {
            "run_id": "a" * 32, "provider_handle": {"provider": "kaggle", "run_id": "a" * 32},
        })
        assert observed["machine_state"]["state"] == state
        assert observed["status"] in MCP_RESULT_STATUSES

    for cleanup_state in PUBLIC_CLEANUP_STATES:
        backend.observation = SimpleNamespace(state="running", result={"cleanup_state": cleanup_state})
        observed = adapter.invoke("owner-1", "experiment_status", {
            "run_id": "a" * 32, "provider_handle": {"provider": "kaggle", "run_id": "a" * 32},
        })
        assert observed["machine_state"]["cleanup_state"] == cleanup_state
        assert "result" not in observed["machine_state"]
        assert "result" not in observed

    backend.observation = SimpleNamespace(state="running", result={"cleanup_state": "provider_gone"})
    with pytest.raises(AdapterError, match="provider_cleanup_state_invalid"):
        adapter.invoke("owner-1", "experiment_status", {
            "run_id": "a" * 32, "provider_handle": {"provider": "kaggle", "run_id": "a" * 32},
        })


def test_modal_provider_observation_matches_shared_conformance_cases():
    from provider_adapter_contract import AdapterError

    cases = json.loads((Path(__file__).parents[1] / "contracts" / "provider-observation-cases.json").read_text(encoding="utf-8"))
    assert cases["schema_version"] == 1
    run_id = cases["expected_run_id"]
    backend = FakeBackend("kaggle")
    adapter = ProviderAdapter(backend, None)
    arguments = {"run_id": run_id, "provider_handle": {"provider": "kaggle", "run_id": run_id}}

    for example in cases["valid"]:
        result = {}
        if example["cleanup_state"] is not None:
            result["cleanup_state"] = example["cleanup_state"]
        if example["result_run_id"] is not None:
            result["run_id"] = example["result_run_id"]
        observation_result = example["result"] if "result" in example else result or None
        backend.observation = SimpleNamespace(state=example["state"], result=observation_result)
        observed = adapter.invoke("owner-1", "experiment_status", arguments)
        assert observed["machine_state"]["state"] == example["state"], example["name"]

    for example in cases["invalid"]:
        result = {}
        if example["cleanup_state"] is not None:
            result["cleanup_state"] = example["cleanup_state"]
        if example["result_run_id"] is not None:
            result["run_id"] = example["result_run_id"]
        observation_result = example["result"] if "result" in example else result or None
        backend.observation = SimpleNamespace(state=example["state"], result=observation_result)
        error = {"state": "provider_observation_state_invalid", "result": "provider_observation_result_invalid",
                 "cleanup": "provider_cleanup_state_invalid",
                 "run_id": "provider_result_run_id_invalid"}[example["failure"]]
        with pytest.raises(AdapterError, match=error):
            adapter.invoke("owner-1", "experiment_status", arguments)


def test_modal_result_envelope_uses_shared_contract_and_rejects_unknown_status():
    from provider_adapter_contract import AdapterError, result_envelope
    from mcp_result_contract import MCP_RESULT_SCHEMA_VERSION, MCP_RESULT_STATUSES

    contract = json.loads((Path(__file__).parent / "contracts" / "mcp-result-envelope.json").read_text(encoding="utf-8"))
    statuses = contract["properties"]["status"]["enum"]
    schema_version = contract["properties"]["schema_version"]["const"]
    for status in statuses:
        result = result_envelope(status=status, summary="ok", state={}, next_actions=[])
        assert result["schema_version"] == schema_version
        assert result["status"] == status
        assert set(contract["required"]).issubset(result)
    assert MCP_RESULT_SCHEMA_VERSION == schema_version
    assert list(MCP_RESULT_STATUSES) == statuses
    with pytest.raises(AdapterError, match="invalid_result_status"):
        result_envelope(status="future", summary="bad", state={}, next_actions=[])
