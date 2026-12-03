from __future__ import annotations

import ast
import copy
import hashlib
import json
import re
from types import SimpleNamespace
from pathlib import Path

import pytest

from provider_adapter_core import (
    AdapterError, GPU_CONTROL_REPOSITORY, HF_WORKLOAD, KAGGLE_WORKLOAD, canonical,
    MODAL_GPU_IMAGE_DIGEST, MODAL_GPU_SOURCE_SHA, MODAL_GPU_WORKLOAD, ProviderAdapter, REPOSITORY,
    SOURCE_SHA, adapter_exception_response, prepare, provider_operation_failure_code,
    provider_submission_failure_state,
)


def provider_evidence():
    value = {"schema_version": 1, "workspace": "unjuno", "environment": "main",
        "usage_limit_usd": "30.00", "credits_used_usd": "0.15", "charges_usd": "0.00",
        "gpu": "T4", "hourly_price_usd": "0.000164", "price_source": "https://modal.com/pricing",
        "verified_at": 900, "expires_at": 1200}
    return {**value, "evidence_id": hashlib.sha256(canonical(value)).hexdigest()}


def provider_evidence_at_usage(credits_used_usd: str):
    value = {key: item for key, item in provider_evidence().items() if key != "evidence_id"}
    value["credits_used_usd"] = credits_used_usd
    return {**value, "evidence_id": hashlib.sha256(canonical(value)).hexdigest()}


def test_modal_canonical_json_matches_shared_cross_runtime_byte_vectors():
    vectors_path = Path(__file__).parents[1] / "contracts" / "canonical-json-vectors.json"
    vectors = json.loads(vectors_path.read_text(encoding="utf-8"))
    for vector in vectors:
        assert canonical(vector["value"]).decode("utf-8") == vector["canonical"], vector["name"]


def test_modal_prepare_validation_matches_shared_cross_runtime_cases():
    from provider_adapter_core import _validate_prepare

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
    from provider_adapter_core import _fingerprint, _validated_run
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
            assert _validated_run(owner, arguments, now=1000)["plan"] == plan, item["name"]
        else:
            with pytest.raises(AdapterError):
                _validated_run(owner, arguments, now=1000)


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
    from provider_adapter_core import AdapterError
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
        observed = adapter.observe("experiment_status", {
            "run_id": "a" * 32, "provider_handle": {"provider": "kaggle", "run_id": "a" * 32},
        })
        assert observed["machine_state"]["state"] == state
        assert observed["status"] in MCP_RESULT_STATUSES

    for cleanup_state in PUBLIC_CLEANUP_STATES:
        backend.observation = SimpleNamespace(state="running", result={"cleanup_state": cleanup_state})
        observed = adapter.observe("experiment_status", {
            "run_id": "a" * 32, "provider_handle": {"provider": "kaggle", "run_id": "a" * 32},
        })
        assert observed["machine_state"]["cleanup_state"] == cleanup_state
        assert "result" not in observed["machine_state"]
        assert "result" not in observed

    backend.observation = SimpleNamespace(state="running", result={"cleanup_state": "provider_gone"})
    with pytest.raises(AdapterError, match="provider_cleanup_state_invalid"):
        adapter.observe("experiment_status", {
            "run_id": "a" * 32, "provider_handle": {"provider": "kaggle", "run_id": "a" * 32},
        })


def test_modal_provider_observation_matches_shared_conformance_cases():
    from provider_adapter_core import AdapterError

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
        observed = adapter.observe("experiment_status", arguments)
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
            adapter.observe("experiment_status", arguments)

def test_modal_result_envelope_uses_shared_contract_and_rejects_unknown_status():
    from provider_adapter_core import AdapterError, _envelope
    from mcp_result_contract import MCP_RESULT_SCHEMA_VERSION, MCP_RESULT_STATUSES

    contract = json.loads((Path(__file__).parent / "contracts" / "mcp-result-envelope.json").read_text(encoding="utf-8"))
    statuses = contract["properties"]["status"]["enum"]
    schema_version = contract["properties"]["schema_version"]["const"]
    for status in statuses:
        result = _envelope(status=status, summary="ok", state={}, next_actions=[])
        assert result["schema_version"] == schema_version
        assert result["status"] == status
        assert set(contract["required"]).issubset(result)
    assert MCP_RESULT_SCHEMA_VERSION == schema_version
    assert list(MCP_RESULT_STATUSES) == statuses
    with pytest.raises(AdapterError, match="invalid_result_status"):
        _envelope(status="future", summary="bad", state={}, next_actions=[])


class FakeBackend:
    def __init__(self, provider):
        self.provider = provider
        self.started = 0
        self.cancelled = 0
        self.reconciled = None
        self.observation = SimpleNamespace(state="succeeded", result={"provider": provider, "gpu_used": True})

    def reconcile(self, run):
        return self.reconciled

    def start(self, run):
        self.started += 1
        return {"provider": self.provider, "run_id": run["id"],
                "plan_fingerprint": run["fingerprint"], "opaque": "handle"}

    def capture(self, handle, **_kwargs):
        return self.observation

    def cleanup(self, handle):
        return None

    def is_clean(self, handle):
        return True

    def cancel(self, handle):
        self.cancelled += 1


def prepared(workload=KAGGLE_WORKLOAD, parameters=None, runtime=300):
    return prepare("owner-1", {
        "workload": workload, "repository": REPOSITORY, "commit": SOURCE_SHA,
        "parameters": parameters or {}, "runtime_seconds": runtime,
        "max_cost_usd": "0", "idempotency_key": "adapter-test-001",
    })


def submission(prepared_value):
    state = prepared_value["machine_state"]
    result = {
        "run_id": state["run_id"], "plan_fingerprint": state["plan_fingerprint"],
        "approved_plan": prepared_value["approved_plan"],
        "authorization": {"authorization_id": "a" * 32,
            "source": "chatgpt_mcp_write_confirmation", "authorized_at": 990, "expires_at": 1100},
    }
    if prepared_value["approved_plan"]["provider"] == "huggingface_space":
        result["zero_gpu_completion"] = {
            "request_id": f"{state['run_id']}-{state['plan_fingerprint'][:12]}",
            "capability": "b" * 64, "expires_at": 1100,
        }
    return result


def test_prepare_is_owner_bound_deterministic_and_free_only():
    first = prepared()
    second = prepared()
    other = prepare("owner-2", {
        "workload": KAGGLE_WORKLOAD, "repository": REPOSITORY, "commit": SOURCE_SHA,
        "parameters": {}, "runtime_seconds": 300, "max_cost_usd": "0",
        "idempotency_key": "adapter-test-001",
    })
    assert first == second
    assert first["machine_state"]["run_id"] != other["machine_state"]["run_id"]
    assert first["approved_plan"]["paid_fallback_allowed"] is False
    assert first["approved_plan"]["known_cost_usd"] == "0"
    assert hashlib.sha256(canonical(first["approved_plan"])).hexdigest() == first["machine_state"]["plan_fingerprint"]


def test_submit_reconciles_kaggle_before_create_and_returns_handle():
    kaggle = FakeBackend("kaggle")
    value = prepared()
    args = submission(value)
    kaggle.reconciled = {"provider": "kaggle", "run_id": args["run_id"],
                         "plan_fingerprint": args["plan_fingerprint"]}
    result = ProviderAdapter(kaggle, FakeBackend("huggingface_space"), clock=lambda: 1000).submit("owner-1", args)
    assert kaggle.started == 0
    assert result["machine_state"]["provider_handle"] == kaggle.reconciled


def test_ambiguous_provider_submission_reconciliation_recovers_same_handle_without_starting_again():
    kaggle = FakeBackend("kaggle")
    run_id = "1" * 32
    fingerprint = "2" * 64
    recovered_handle = {"provider": "kaggle", "run_id": run_id,
                        "plan_fingerprint": fingerprint, "version": 7}
    kaggle.reconciled = recovered_handle
    run = {"id": run_id, "fingerprint": fingerprint,
           "plan": {"provider": "kaggle"}}

    result = ProviderAdapter(kaggle, None).reconcile_submission(run)

    assert result["status"] == "pending"
    assert result["machine_state"]["state"] == "running"
    assert result["machine_state"]["provider_handle"] == recovered_handle
    assert kaggle.started == 0, "reconciliation must never submit a replacement job"


def test_provider_submission_failures_stay_uncertain_unless_pre_submit_rejection_is_proven():
    assert provider_submission_failure_state("provider_submission", "kaggle_submission_unknown") == "uncertain"
    assert provider_submission_failure_state("submission_persistence", "provider_operation_failed") == "uncertain"
    assert provider_submission_failure_state("worker_spawn", "provider_submit_worker_spawn_unknown") == "uncertain"
    assert provider_submission_failure_state("provider_submission", "kaggle_quota_insufficient") == "failed"
    assert provider_submission_failure_state("submission_validation", "invalid_arguments") == "failed"
    assert provider_submission_failure_state("provider_submission", "provider_state_unavailable") == "uncertain"


def test_adapter_exception_mapping_limits_auth_errors_to_request_verification():
    assert adapter_exception_response(RuntimeError("adapter auth is not configured"), None) == (
        "provider_not_configured", 503)
    assert adapter_exception_response(ValueError("invalid_delegation"), None) == ("invalid_delegation", 400)
    assert adapter_exception_response(PermissionError("invalid_delegation"), None) == ("invalid_delegation", 401)
    assert adapter_exception_response(FileExistsError("delegation_replayed"), None) == ("delegation_replayed", 409)
    assert adapter_exception_response(ValueError("provider response invalid"), "experiment_status") == (
        "provider_operation_failed", 503)
    assert adapter_exception_response(PermissionError("provider auth expired"), "training_status") == (
        "provider_operation_failed", 503)
    assert adapter_exception_response(ValueError("artifact unavailable"), "training_artifact") == (
        "artifact_retrieval_failed", 503)


def test_adapter_typed_errors_retain_their_documented_status():
    assert adapter_exception_response(AdapterError("cleanup_not_confirmed", 503), "experiment_status") == (
        "cleanup_not_confirmed", 503)


def test_submission_validation_has_no_provider_side_effect():
    kaggle = FakeBackend("kaggle")
    value = prepared()
    args = submission(value)
    adapter = ProviderAdapter(kaggle, FakeBackend("huggingface_space"), clock=lambda: 1000)
    run = adapter.validate_submission("owner-1", args)
    assert run["id"] == args["run_id"]
    assert run["fingerprint"] == args["plan_fingerprint"]
    assert kaggle.started == 0
    result = adapter.submit_validated(run)
    assert result["machine_state"]["provider_handle"]["run_id"] == args["run_id"]
    assert kaggle.started == 1


def test_modified_plan_and_expired_authorization_are_rejected():
    value = prepared()
    args = submission(value)
    args["approved_plan"]["runtime_seconds"] = 301
    with pytest.raises(AdapterError, match="plan_or_authorization_invalid"):
        ProviderAdapter(FakeBackend("kaggle"), None, clock=lambda: 1000).submit("owner-1", args)

    clean = submission(prepared())
    with pytest.raises(AdapterError, match="plan_or_authorization_invalid"):
        ProviderAdapter(FakeBackend("kaggle"), None, clock=lambda: 1000).submit("owner-2", clean)


def test_huggingface_artifact_reference_is_fixed_and_bounded():
    parameters = {"artifact_repo_id": "Unjuno/gpu-control-orbitune-artifacts",
        "artifact_revision": "b" * 40, "artifact_path": f"runs/{'c' * 32}/orbitune-output.zip",
        "artifact_sha256": "d" * 64}
    result = prepared(HF_WORKLOAD, parameters, 30)
    assert result["approved_plan"]["provider"] == "huggingface_space"
    parameters["artifact_repo_id"] = "attacker/repo"
    with pytest.raises(AdapterError, match="invalid_arguments"):
        prepared(HF_WORKLOAD, parameters, 30)


def test_kaggle_plan_pins_the_reviewed_staged_bundle_digest():
    """Keep the adapter manifest aligned with the exact staged workload bytes."""
    plan = prepared()["approved_plan"]
    assert plan["image_digest"] == (
        "sha256:09742cdf89ec6646e0a227bfd88252aed7b7a44a854899d8bd3eea8da6a9f8bd"
    )
    assert plan["workload_manifest"]["image_digest"] == plan["image_digest"]


def test_terminal_observation_requires_cleanup_and_kaggle_cancel_is_blocked():
    backend = FakeBackend("kaggle")
    adapter = ProviderAdapter(backend, None, clock=lambda: 1000)
    value = prepared()
    args = submission(value)
    submitted = adapter.submit("owner-1", args)
    handle = submitted["machine_state"]["provider_handle"]
    observed = adapter.observe("experiment_status", {"run_id": args["run_id"], "provider_handle": handle})
    assert observed["machine_state"]["state"] == "succeeded"
    assert observed["machine_state"]["result"]["cleanup_state"] == "confirmed"
    cancelled = adapter.observe("experiment_cancel", {"run_id": args["run_id"], "provider_handle": handle})
    assert cancelled["blocking_reason"] == "CANCELLATION_UNSUPPORTED"


def test_huggingface_zerogpu_cancel_is_blocked_without_calling_the_provider():
    backend = FakeBackend("huggingface_space")
    adapter = ProviderAdapter(FakeBackend("kaggle"), backend, clock=lambda: 1000)
    parameters = {
        "artifact_repo_id": "Unjuno/gpu-control-orbitune-artifacts",
        "artifact_revision": "b" * 40,
        "artifact_path": f"runs/{'c' * 32}/orbitune-output.zip",
        "artifact_sha256": "d" * 64,
    }
    value = prepared(HF_WORKLOAD, parameters, 30)
    args = submission(value)
    submitted = adapter.submit("owner-1", args)
    handle = submitted["machine_state"]["provider_handle"]

    cancelled = adapter.observe("experiment_cancel", {
        "run_id": args["run_id"], "provider_handle": handle,
    })

    assert cancelled["blocking_reason"] == "CANCELLATION_UNSUPPORTED"
    assert cancelled["machine_state"]["state"] == "running"
    assert backend.cancelled == 0


def test_huggingface_durable_completion_receipt_uses_existing_result_normalizer_without_space_poll():
    from provider_runtime.huggingface_space_backend import HuggingFaceSpaceBackend

    backend = object.__new__(HuggingFaceSpaceBackend)
    backend.settings = SimpleNamespace(hf_space_allowlist={"Unjuno/orbitune-zero-gpu"})
    request_id = f"{'a' * 32}-{'b' * 12}"
    receipt = {"request_id": request_id, "state": "succeeded", "result": {
        "score": 1.25, "device": "NVIDIA T4", "gpu_used": True, "exit_code": 0,
        "checksum": "c" * 64, "runtime_seconds": 4.5,
    }}
    handle = {"request_id": request_id, "space_id": "Unjuno/orbitune-zero-gpu",
        "space_revision": "d" * 40, "run_id": "a" * 32, "plan_fingerprint": "b" * 64,
        "source_sha": "e" * 40, "image_digest": "contract", "started_at": 100}

    observation = backend.inspect(handle, completion_receipt=receipt)

    assert observation.state == "succeeded"
    assert observation.result["gpu_used"] is True
    assert observation.result["metrics"] == {"score": 1.25}
    assert observation.result["cleanup_state"] == "pending"
    assert handle["observation"] == receipt


def test_huggingface_completion_receipt_must_match_the_deterministic_request_id():
    from provider_runtime.huggingface_space_backend import HuggingFaceSpaceBackend

    backend = object.__new__(HuggingFaceSpaceBackend)
    backend.settings = SimpleNamespace(hf_space_allowlist={"Unjuno/orbitune-zero-gpu"})
    handle = {"request_id": f"{'a' * 32}-{'b' * 12}",
        "space_id": "Unjuno/orbitune-zero-gpu", "space_revision": "d" * 40,
        "run_id": "a" * 32, "plan_fingerprint": "b" * 64, "source_sha": "e" * 40,
        "image_digest": "contract", "started_at": 100}
    with pytest.raises(RuntimeError, match="not bound to the request"):
        backend.inspect(handle, completion_receipt={
            "request_id": "f" * 32 + "-" + "b" * 12, "state": "failed",
        })


@pytest.mark.parametrize("redirect_status", [307, 308])
def test_zero_gpu_completion_callback_rejects_redirects_without_forwarding_capability(
        monkeypatch, redirect_status):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread
    from urllib.request import build_opener
    import provider_runtime.huggingface_space_backend as space_backend

    target_calls = []
    target = HTTPServer(("127.0.0.1", 0), type("TargetHandler", (BaseHTTPRequestHandler,), {
        "do_POST": lambda self: (target_calls.append(1), self.send_response(204), self.end_headers()),
        "log_message": lambda *_args: None,
    }))
    target_thread = Thread(target=target.serve_forever, daemon=True)
    target_thread.start()
    redirect = HTTPServer(("127.0.0.1", 0), type("RedirectHandler", (BaseHTTPRequestHandler,), {
        "do_POST": lambda self: (self.send_response(redirect_status),
            self.send_header("Location", f"http://127.0.0.1:{target.server_port}/collect"),
            self.end_headers()),
        "log_message": lambda *_args: None,
    }))
    redirect_thread = Thread(target=redirect.serve_forever, daemon=True)
    redirect_thread.start()
    try:
        monkeypatch.setattr(space_backend, "_COMPLETION_CALLBACK_URL",
            f"http://127.0.0.1:{redirect.server_port}/zerogpu/completion")
        monkeypatch.setattr(space_backend, "_COMPLETION_OPENER",
            build_opener(space_backend._RejectCompletionRedirects()))
        request_id = f"{'a' * 32}-{'b' * 12}"
        space_backend.HuggingFaceSpaceBackend._publish_completion_receipt({
            "id": "a" * 32, "fingerprint": "c" * 64,
            "zero_gpu_completion": {"request_id": request_id, "capability": "d" * 64,
                "expires_at": 1000},
        }, request_id, {"request_id": request_id, "state": "failed"})
        assert target_calls == []
    finally:
        redirect.shutdown()
        redirect.server_close()
        redirect_thread.join(timeout=2)
        target.shutdown()
        target.server_close()
        target_thread.join(timeout=2)


def test_huggingface_missing_space_receipt_is_not_a_terminal_failure():
    from provider_runtime.huggingface_space_backend import (
        HuggingFaceSpaceBackend, ProviderStateUnavailable,
    )

    request_id = f"{'a' * 32}-{'b' * 12}"
    with pytest.raises(ProviderStateUnavailable):
        HuggingFaceSpaceBackend._response(
            {"request_id": request_id, "state": "unknown"}, request_id,
        )
    assert adapter_exception_response(ProviderStateUnavailable(), "experiment_status") == (
        "provider_state_unavailable", 503,
    )


def test_external_artifact_is_read_only_through_exact_run_binding():
    class FakeArtifactStore:
        def read(self, reference, *, offset, max_bytes):
            assert reference["run_id"] == "f" * 32
            assert offset == 12
            assert max_bytes == 24
            return {"artifact_id": "orbitune-output.zip", "sha256": "a" * 64,
                    "size_bytes": 100, "offset": 12, "next_offset": 36,
                    "eof": False, "encoding": "base64", "full_file_verified": True,
                    "verification_method": "exact_revision_size_and_sha256", "data": "YWJj"}

    adapter = ProviderAdapter(FakeBackend("kaggle"), None, artifact_store=FakeArtifactStore())
    handle = {"provider": "kaggle", "run_id": "f" * 32,
              "plan_fingerprint": "e" * 64}
    reference = {"run_id": "f" * 32}
    value = adapter.invoke("owner-1", "experiment_artifact", {
        "run_id": "f" * 32, "artifact_id": "orbitune-output.zip",
        "offset": 12, "length": 24, "provider_handle": handle,
        "external_artifact": reference,
    })
    assert value["status"] == "ok"
    assert value["machine_state"]["sha256"] == "a" * 64
    assert value["machine_state"]["full_file_verified"] is True
    with pytest.raises(AdapterError, match="artifact_reference_mismatch"):
        adapter.invoke("owner-1", "experiment_artifact", {
            "run_id": "f" * 32, "artifact_id": "orbitune-output.zip",
            "offset": 12, "length": 24, "provider_handle": handle,
            "external_artifact": {"run_id": "0" * 32},
        })


def test_capabilities_includes_owner_training_adapter_readiness_without_secrets():
    readiness = {"profile_configured": True, "control_plane_configured": True, "admission_enabled": False,
        "ready": False, "blocker": "OWNER_TRAINING_ADMISSION_DISABLED"}
    result = ProviderAdapter(None, None, owner_training=readiness).capabilities()
    assert result["machine_state"]["owner_selected_training"] == readiness
    assert "image_id" not in result["machine_state"]["owner_selected_training"]


def test_capabilities_provider_and_workload_projection_comes_from_shared_catalogs():
    from provider_catalog import PROVIDER_CATALOG, PROVIDERS, PROVIDER_ROUTES
    from workload_registry import WORKLOADS

    result = ProviderAdapter(FakeBackend("kaggle"), FakeBackend("huggingface_space"),
        FakeBackend("modal_gpu")).capabilities()
    adapter_workloads = [workload for workload in WORKLOADS.values()
        if workload.get("adapter_manifest") is not None and
        PROVIDER_ROUTES[workload["provider"]]["adapter_hosted"]]
    expected_providers = []
    seen = set()
    for workload in adapter_workloads:
        route_id = workload["provider"]
        if route_id in seen:
            continue
        seen.add(route_id)
        provider = PROVIDERS[PROVIDER_ROUTES[route_id]["provider"]]
        expected_providers.append({"id": route_id, "configured": True,
            "paid_fallback": provider.get("paid_fallback_allowed", False)})
    state = result["machine_state"]
    assert state["providers"] == expected_providers
    assert state["workloads"] == [workload["id"] for workload in adapter_workloads]
    assert set(PROVIDER_ROUTES) == set(PROVIDER_CATALOG["routes"])


def test_stalled_kaggle_is_blocked_without_cleanup_or_replacement():
    backend = FakeBackend("kaggle")
    backend.capture = lambda _handle: SimpleNamespace(state="running", result={
        "provider": "kaggle", "lifecycle_condition": "provider_deadline_exceeded",
        "cleanup_state": "unconfirmed", "replacement_submission_allowed": False,
    })
    backend.cleanup = lambda _handle: pytest.fail("non-terminal Kaggle run must not be cleaned")
    adapter = ProviderAdapter(backend, None, clock=lambda: 1000)
    value = prepared()
    args = submission(value)
    handle = adapter.submit("owner-1", args)["machine_state"]["provider_handle"]

    observed = adapter.observe(
        "experiment_status", {"run_id": args["run_id"], "provider_handle": handle})

    assert observed["status"] == "blocked"
    assert observed["blocking_reason"] == "PROVIDER_DEADLINE_EXCEEDED_CLEANUP_UNCONFIRMED"
    assert observed["machine_state"]["state"] == "running"
    assert observed["machine_state"]["replacement_submission_allowed"] is False
    assert "result" not in observed["machine_state"]
    assert observed["next_allowed_actions"] == ["experiment_status"]


def test_experiment_result_withholds_running_provider_payload_until_terminal_cleanup():
    backend = FakeBackend("huggingface_space")
    backend.observation = SimpleNamespace(state="running", result={
        "provider": "huggingface_space", "metrics": {"score": 0.97},
        "cleanup_state": "pending",
    })
    backend.cleanup = lambda _handle: pytest.fail("a running evaluation must not be cleaned")
    adapter = ProviderAdapter(None, backend, clock=lambda: 1000)

    observed = adapter.observe("experiment_result", {
        "run_id": "a" * 32,
        "provider_handle": {"provider": "huggingface_space", "run_id": "a" * 32},
    })

    assert observed["status"] == "blocked"
    assert observed["blocking_reason"] == "RESULT_NOT_READY"
    assert observed["machine_state"]["state"] == "running"
    assert observed["machine_state"]["cleanup_state"] == "pending"
    assert observed["machine_state"]["result_available"] is False
    assert "result" not in observed
    assert "result" not in observed["machine_state"]
    assert observed["next_allowed_actions"] == ["experiment_status"]


def test_approved_runtime_upgrades_legacy_kaggle_handle_before_observation():
    backend = FakeBackend("kaggle")
    captured = []
    backend.capture = lambda handle: (
        captured.append(handle) or SimpleNamespace(state="running", result=None))
    adapter = ProviderAdapter(backend, None, clock=lambda: 1000)
    legacy = {"provider": "kaggle", "run_id": "f" * 32,
              "plan_fingerprint": "e" * 64, "opaque": "legacy"}

    observed = adapter.observe("experiment_status", {
        "run_id": "f" * 32, "provider_handle": legacy, "runtime_seconds": 300})

    assert observed["status"] == "pending"
    assert captured[0]["runtime_seconds"] == 300
    assert "runtime_seconds" not in legacy
    with pytest.raises(AdapterError, match="provider_handle_mismatch"):
        adapter.observe("experiment_status", {
            "run_id": "f" * 32,
            "provider_handle": {**legacy, "runtime_seconds": 120},
            "runtime_seconds": 300,
        })


def test_modal_gpu_plan_is_fixed_paid_bounded_and_owner_bound():
    value = prepare("owner-1", {
        "workload": MODAL_GPU_WORKLOAD, "repository": GPU_CONTROL_REPOSITORY,
        "commit": MODAL_GPU_SOURCE_SHA, "parameters": {}, "runtime_seconds": 30,
        "max_cost_usd": "0.01", "idempotency_key": "modal-gpu-test-001",
        "provider_evidence": provider_evidence(),
    })
    plan = value["approved_plan"]
    assert plan["provider"] == "modal_gpu"
    assert plan["cost_classification"] == "PAID_BOUNDED"
    assert plan["max_cost_usd"] == "0.01"
    assert plan["known_cost_usd"] is None
    assert plan["image_digest"] == MODAL_GPU_IMAGE_DIGEST
    assert plan["workload_manifest"]["gpu"] == "T4"
    assert plan["workload_manifest"]["network"] == "blocked"
    assert plan["workload_manifest"]["max_runtime_seconds"] == 30

    args = submission(value)
    modal_gpu = FakeBackend("modal_gpu")
    result = ProviderAdapter(None, None, modal_gpu, clock=lambda: 1000).submit("owner-1", args)
    assert result["machine_state"]["provider"] == "modal_gpu"
    assert modal_gpu.started == 1

    above_internal_project_limit = prepare("owner-1", {
        "workload": MODAL_GPU_WORKLOAD, "repository": GPU_CONTROL_REPOSITORY,
        "commit": MODAL_GPU_SOURCE_SHA, "parameters": {}, "runtime_seconds": 30,
        "max_cost_usd": "0.01", "idempotency_key": "modal-gpu-test-003",
        "provider_evidence": provider_evidence_at_usage("1.00"),
    })
    another_backend = FakeBackend("modal_gpu")
    ProviderAdapter(None, None, another_backend, clock=lambda: 1000).submit(
        "owner-1", submission(above_internal_project_limit))
    assert another_backend.started == 1

    exhausted_outer_limit = prepare("owner-1", {
        "workload": MODAL_GPU_WORKLOAD, "repository": GPU_CONTROL_REPOSITORY,
        "commit": MODAL_GPU_SOURCE_SHA, "parameters": {}, "runtime_seconds": 30,
        "max_cost_usd": "0.01", "idempotency_key": "modal-gpu-test-004",
        "provider_evidence": provider_evidence_at_usage("30.00"),
    })
    with pytest.raises(AdapterError, match="provider_evidence_expired_or_exhausted"):
        ProviderAdapter(None, None, FakeBackend("modal_gpu"), clock=lambda: 1000).submit(
            "owner-1", submission(exhausted_outer_limit))

    with pytest.raises(AdapterError, match="invalid_arguments"):
        prepare("owner-1", {
            "workload": MODAL_GPU_WORKLOAD, "repository": GPU_CONTROL_REPOSITORY,
            "commit": MODAL_GPU_SOURCE_SHA, "parameters": {}, "runtime_seconds": 30,
            "max_cost_usd": "1.00", "idempotency_key": "modal-gpu-test-002",
            "provider_evidence": provider_evidence(),
        })
