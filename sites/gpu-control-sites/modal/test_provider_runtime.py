import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from provider_runtime import (
    Observation, ProviderSettings, __all__ as provider_runtime_exports, bounded_text,
)
from provider_runtime.contracts import (
    is_successful_candidate_observation, provider_run_identity,
)
from provider_runtime.provider_lifecycle_contract import (
    PROVIDER_OBSERVATION_STATES,
    PROVIDER_TERMINAL_STATES,
    PUBLIC_CLEANUP_STATES,
    TRAINING_CANCELLABLE_STATES,
    TRAINING_RECONCILIATION_ORDER,
    TRAINING_RECONCILIATION_STATES,
    TRAINING_TERMINAL_STATES,
)
from provider_runtime.huggingface_artifacts import HuggingFaceArtifactStore
from provider_runtime.huggingface_space_backend import HuggingFaceSpaceBackend
from provider_runtime.artifact_parameters import is_allowlisted_artifact_repository, is_provider_artifact_parameters
from provider_runtime.lowercase_hex import is_sha256_hex
from provider_runtime.git_commit import is_git_commit_sha
from provider_runtime.orbitune_workload import (
    ORBITUNE_REPOSITORY, ORBITUNE_SOURCE_SHA, _pin_source_identity,
    _require_registered_source_sha, staged_bundle_digest,
    staged_space_payload_digest,
)
from provider_runtime import kaggle_backend
from provider_runtime.kaggle_backend import KaggleBackend, KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS
from workload_registry import WORKLOADS


def test_orbitune_source_pin_is_shared_and_rendered_for_standalone_workloads():
    kaggle = WORKLOADS["kaggle_training"]
    evaluation = WORKLOADS["huggingface_evaluation"]
    assert ORBITUNE_REPOSITORY == kaggle["repository"] == evaluation["repository"]
    assert ORBITUNE_SOURCE_SHA == kaggle["source_sha"] == evaluation["source_sha"]
    assert kaggle["adapter_manifest"]["source_sha"] == ORBITUNE_SOURCE_SHA
    assert evaluation["adapter_manifest"]["source_sha"] == ORBITUNE_SOURCE_SHA

    marker = "__GPU_CONTROL_ORBITUNE_SOURCE_SHA__"
    repository_marker = "__GPU_CONTROL_ORBITUNE_SOURCE_REPOSITORY__"
    modal_root = Path(__file__).parent
    templates = (
        modal_root / "provider_runtime/workloads/orbitune-kaggle-100/train.py",
        modal_root / "provider_runtime/workloads/orbitune-zero-gpu-eval/app.py",
    )
    for path in templates:
        source = path.read_text(encoding="utf-8")
        assert source.count(marker) == 1
        assert ORBITUNE_SOURCE_SHA not in source
    assert _pin_source_identity(
        f'SOURCE_REPOSITORY = "{repository_marker}"\nSOURCE_SHA = "{marker}"',
        ORBITUNE_SOURCE_SHA,
    ) == (
        f'SOURCE_REPOSITORY = "{ORBITUNE_REPOSITORY}"\n'
        f'SOURCE_SHA = "{ORBITUNE_SOURCE_SHA}"'
    )
    with pytest.raises(ValueError, match="registered Orbitune source SHA"):
        _pin_source_identity(f'SOURCE_SHA = "{marker}"', "0" * 40)
    with pytest.raises(ValueError, match="source identity template is invalid"):
        _pin_source_identity(f'SOURCE_SHA = "{marker}"; OTHER = "{marker}"', ORBITUNE_SOURCE_SHA)
    with pytest.raises(ValueError, match="registered Orbitune source SHA"):
        _require_registered_source_sha("0" * 40)
    assert _require_registered_source_sha(ORBITUNE_SOURCE_SHA) == ORBITUNE_SOURCE_SHA


def test_orbitune_staged_payload_digests_keep_their_exact_file_contracts(tmp_path):
    bundle = tmp_path / "bundle"
    (bundle / "orbitune").mkdir(parents=True)
    (bundle / "train.py").write_bytes(b"train")
    (bundle / "orbitune/model.py").write_bytes(b"model")
    assert staged_bundle_digest(bundle) == (
        "sha256:9272ae5e384821fc459363bf30f67832afc6658197d4caf3b710596e9d6bd95c"
    )

    space = tmp_path / "space"
    (space / "orbitune").mkdir(parents=True)
    (space / "README.md").write_bytes(b"readme")
    (space / "app.py").write_bytes(b"app")
    (space / "requirements.txt").write_bytes(b"req")
    (space / "orbitune/model.py").write_bytes(b"model")
    assert staged_space_payload_digest(space) == (
        "sha256:00522fc74c5d14ba208ff8175554a9f00200939f41fdd8c8af3eb007280f3e69"
    )


def test_contracts_are_bounded_and_reject_unknown_states() -> None:
    assert bounded_text([b"abc", "def"], 4) == ("abcd", True)
    for state in PROVIDER_OBSERVATION_STATES:
        assert Observation(state, {"ok": True}).state == state
    for state in PUBLIC_CLEANUP_STATES:
        assert Observation("succeeded", {"cleanup_state": state}).result["cleanup_state"] == state
    assert provider_runtime_exports == ["Observation", "ProviderSettings", "bounded_text"]
    with pytest.raises(ValueError, match="unsupported state"):
        Observation("unknown")
    with pytest.raises(ValueError, match="unsupported cleanup state"):
        Observation("succeeded", {"cleanup_state": "cleaned"})
    with pytest.raises(ValueError, match="unsupported cleanup state"):
        Observation("succeeded", {"cleanup_state": None})
    with pytest.raises(ValueError, match="invalid observation result"):
        Observation("succeeded", [])


def test_successful_candidate_observation_requires_matching_success_evidence():
    result = {"provider": "kaggle", "source_sha": "a" * 40,
              "gpu_used": True, "exit_code": 0}
    for state in ("running", "failed", "cancelled"):
        assert not is_successful_candidate_observation(Observation(state, result), "kaggle", "a" * 40)
    assert is_successful_candidate_observation(Observation("succeeded", result), "kaggle", "a" * 40)
    for mutation in (
        {"provider": "huggingface_space"}, {"source_sha": "b" * 40},
        {"gpu_used": False}, {"exit_code": 1}, {"exit_code": False},
    ):
        assert not is_successful_candidate_observation(
            Observation("succeeded", result | mutation), "kaggle", "a" * 40,
        )


def test_provider_run_identity_is_shared_by_kaggle_and_huggingface_handles():
    run = {
        "id": "run-123", "fingerprint": "f" * 64, "started_at": 123,
        "plan": {"image_digest": "sha256:" + "a" * 64},
    }
    assert provider_run_identity(run, "Provider") == {
        "run_id": "run-123", "plan_fingerprint": "f" * 64,
        "image_digest": "sha256:" + "a" * 64, "started_at": 123,
    }
    with pytest.raises(ValueError, match="Provider run plan is unavailable"):
        provider_run_identity({"id": "run-123"}, "Provider")
    with pytest.raises(ValueError, match="Provider run identity is incomplete"):
        provider_run_identity({**run, "started_at": True}, "Provider")

    contract_tree = ast.parse(
        (Path(__file__).parent / "provider_runtime" / "contracts.py").read_text(encoding="utf-8")
    )
    assert sum(
        isinstance(node, ast.FunctionDef) and node.name == "provider_run_identity"
        for node in ast.walk(contract_tree)
    ) == 1
    assert KaggleBackend._handle(
        {**run, "plan": {**run["plan"], "runtime_seconds": 60}},
        owner="owner", slug="kernel", version=4, source_sha="c" * 40,
    ) == {
        "provider": "kaggle", "owner": "owner", "kernel_slug": "kernel",
        "version": 4, "source_sha": "c" * 40, **provider_run_identity(run, "Kaggle"),
        "runtime_seconds": 60,
    }
    assert HuggingFaceSpaceBackend._handle(
        run, "owner/space", "request-1", "c" * 40,
    ) == {
        "provider": "huggingface_space", "space_id": "owner/space",
        "request_id": "request-1", "source_sha": "c" * 40,
        **provider_run_identity(run, "Hugging Face"),
    }
    for module in ("kaggle_backend.py", "huggingface_space_backend.py"):
        tree = ast.parse(
            (Path(__file__).parent / "provider_runtime" / module).read_text(encoding="utf-8")
        )
        method = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "_handle"
        )
        assert any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "provider_run_identity"
            for node in ast.walk(method)
        )


def test_training_reconciliation_order_matches_the_canonical_contract() -> None:
    contract_path = Path(__file__).resolve().parents[1] / "contracts" / "provider-lifecycle-states.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    assert list(TRAINING_RECONCILIATION_STATES) == contract["training_reconciliation_states"]
    assert TRAINING_RECONCILIATION_ORDER == contract["training_reconciliation_order"]
    assert list(TRAINING_CANCELLABLE_STATES) == contract["training_cancellable_states"]
    assert set(TRAINING_CANCELLABLE_STATES) <= set(contract["training_observation_states"])
    assert "uncertain" not in TRAINING_RECONCILIATION_STATES
    ranks = [TRAINING_RECONCILIATION_ORDER[state] for state in TRAINING_RECONCILIATION_STATES]
    assert ranks == sorted(ranks)
    terminal_rank = TRAINING_RECONCILIATION_ORDER[TRAINING_RECONCILIATION_STATES[-1]]
    assert {TRAINING_RECONCILIATION_ORDER[state] for state in TRAINING_TERMINAL_STATES} == {terminal_rank}


@pytest.mark.parametrize("backend_type", [HuggingFaceSpaceBackend, KaggleBackend])
@pytest.mark.parametrize("state", PROVIDER_OBSERVATION_STATES)
def test_backend_cleanup_uses_canonical_provider_terminal_states(backend_type, state):
    backend = object.__new__(backend_type)
    backend.inspect = lambda _handle: Observation(state)
    expected_terminal = state in PROVIDER_TERMINAL_STATES

    assert backend.is_clean({}) is expected_terminal
    if expected_terminal:
        backend.cleanup({})
    else:
        with pytest.raises(RuntimeError):
            backend.cleanup({})


def test_git_commit_syntax_matches_shared_cross_runtime_hex_vectors() -> None:
    vectors_path = Path(__file__).resolve().parents[1] / "contracts" / "lowercase-hex-vectors.json"
    vectors = json.loads(vectors_path.read_text(encoding="utf-8"))
    commit_vector = next(vector for vector in vectors if vector["name"] == "commit-sha-20-bytes")
    assert commit_vector["byte_length"] == 20
    for value in commit_vector["valid"]:
        assert is_git_commit_sha(value), "shared commit vector must be accepted by Modal"
    for value in commit_vector["invalid"]:
        assert not is_git_commit_sha(value), "shared commit vector must be rejected by Modal"


def test_kaggle_runner_projects_only_its_token_and_explicit_process_environment(monkeypatch):
    captured = {}

    def fake_run(argv, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")

    for key in KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS:
        monkeypatch.delenv(key, raising=False)
        monkeypatch.setenv(key, f"allowed-{key.lower()}")
    monkeypatch.setenv("KAGGLE_API_TOKEN", "kaggle-token")
    monkeypatch.setenv("HF_ARTIFACT_WRITE_TOKEN", "hub-write-token")
    monkeypatch.setenv("HF_SPACE_READ_TOKEN", "hub-read-token")
    monkeypatch.setenv("RUNPOD_API_KEY", "runpod-token")
    monkeypatch.setenv("MODAL_TOKEN_SECRET", "modal-token")
    monkeypatch.setenv("GATEWAY_DATABASE_URL", "postgresql://secret")
    monkeypatch.setenv("GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_B64", "signing-key")
    monkeypatch.setattr(kaggle_backend.subprocess, "run", fake_run)

    response = kaggle_backend._default_runner(("kaggle", "quota", "--format", "json"))

    assert response.returncode == 0
    assert captured["env"]["KAGGLE_API_TOKEN"] == "kaggle-token"
    assert captured["env"]["HOME"] != str(Path.home())
    assert not Path(captured["env"]["HOME"]).exists()
    assert set(captured["env"]) == KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS | {"KAGGLE_API_TOKEN", "HOME"}
    assert "KAGGLE_API_TOKEN" not in KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS
    for key in KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS:
        assert captured["env"][key] == f"allowed-{key.lower()}"
    for key in ("HF_ARTIFACT_WRITE_TOKEN", "HF_SPACE_READ_TOKEN", "RUNPOD_API_KEY", "MODAL_TOKEN_SECRET",
                "GATEWAY_DATABASE_URL", "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_B64"):
        assert key not in captured["env"]
    assert captured["shell"] is False


@pytest.mark.parametrize("token", [None, "", " token", "token ", "token value"])
def test_kaggle_runner_requires_one_explicit_worker_token(monkeypatch, token):
    if token is None:
        monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)
    else:
        monkeypatch.setenv("KAGGLE_API_TOKEN", token)
    monkeypatch.setattr(
        kaggle_backend.subprocess, "run",
        lambda *_args, **_kwargs: pytest.fail("Kaggle CLI must not run without its worker token"),
    )

    with pytest.raises(RuntimeError, match="worker token"):
        kaggle_backend._default_runner(("kaggle", "quota", "--format", "json"))


def test_provider_settings_accept_only_fixed_secret_bearing_boundaries(tmp_path: Path) -> None:
    settings = ProviderSettings(
        enable_kaggle=True,
        kaggle_api_token="kaggle-token",
        kaggle_username="UnjunoOrg",
        kaggle_staging_root=str(tmp_path / "stage"),
        kaggle_source_cache_root=str(tmp_path / "cache"),
        enable_huggingface_space=True,
        hf_space_read_token="hf-read",
        hf_artifact_write_token="hf-write",
        hf_artifact_repositories=("Unjuno/private-artifacts",),
        hf_space_allowlist=("Unjuno/private-zero-gpu",),
    )
    settings.validate()


def test_provider_settings_redacts_and_separates_secrets() -> None:
    settings = ProviderSettings(
        kaggle_api_token="kaggle-secret",
        hf_space_read_token="hf-secret",
        hf_artifact_write_token="hf-secret",
        hf_artifact_repositories=("Unjuno/artifacts",),
    )
    rendered = repr(settings)
    assert "kaggle-secret" not in rendered
    assert "hf-secret" not in rendered
    with pytest.raises(ValueError, match="must be distinct"):
        settings.validate()


def test_shared_huggingface_artifact_parameter_contract_is_exact_and_allowlisted() -> None:
    parameters = {
        "artifact_repo_id": "Unjuno/private-artifacts",
        "artifact_revision": "a" * 40,
        "artifact_path": f"runs/{'b' * 32}/orbitune-output.zip",
        "artifact_sha256": "c" * 64,
    }
    allowed = ("Unjuno/private-artifacts",)
    assert is_sha256_hex("c" * 64)
    assert not is_sha256_hex("C" * 64)
    assert not is_sha256_hex("c" * 64 + "\n")
    assert is_allowlisted_artifact_repository(
        "Unjuno/private-artifacts", allowed_repositories=allowed)
    assert not is_allowlisted_artifact_repository(
        "attacker/repo", allowed_repositories=allowed)
    assert is_provider_artifact_parameters(parameters, allowed_repositories=allowed)
    assert not is_provider_artifact_parameters(parameters, allowed_repositories=())
    assert not is_provider_artifact_parameters(
        {**parameters, "extra": "field"}, allowed_repositories=allowed)
    assert not is_provider_artifact_parameters(
        {**parameters, "artifact_revision": "A" * 40}, allowed_repositories=allowed)
    assert not is_provider_artifact_parameters(
        {**parameters, "artifact_path": parameters["artifact_path"] + "\n"},
        allowed_repositories=allowed)
    assert not is_provider_artifact_parameters(None, allowed_repositories=allowed)


@pytest.mark.parametrize("change", [
    {"kaggle_staging_root": "relative"},
    {"kaggle_api_token": "token with spaces"},
    {"hf_artifact_repositories": ("not-a-resource",)},
    {"hf_space_allowlist": ()},
])
def test_provider_settings_fail_closed(tmp_path: Path, change: dict) -> None:
    values = dict(
        enable_kaggle=True, kaggle_api_token="kaggle-token", kaggle_username="UnjunoOrg",
        kaggle_staging_root=str(tmp_path / "stage"), kaggle_source_cache_root=str(tmp_path / "cache"),
        enable_huggingface_space=True, hf_space_read_token="hf-read",
        hf_artifact_repositories=("Unjuno/private-artifacts",),
        hf_space_allowlist=("Unjuno/private-zero-gpu",),
    )
    values.update(change)
    with pytest.raises(ValueError):
        ProviderSettings(**values).validate()


def test_private_artifact_read_verifies_full_file_before_returning_chunk(tmp_path: Path) -> None:
    payload = b"verified-private-artifact"
    blob = tmp_path / "hub-cache-blob"
    blob.write_bytes(payload)
    artifact = tmp_path / "orbitune-output.zip"
    artifact.symlink_to(blob)
    revision = "a" * 40
    run_id = "b" * 32
    settings = ProviderSettings(
        hf_artifact_write_token="hf-write",
        hf_artifact_repositories=("Unjuno/private-artifacts",),
    )
    api = SimpleNamespace(repo_info=lambda **_kwargs: SimpleNamespace(private=True, sha=revision))
    store = HuggingFaceArtifactStore(
        settings, api=api, downloader=lambda **_kwargs: str(artifact), max_bytes=1024)
    reference = {
        "service": "huggingface_hub", "repo_id": "Unjuno/private-artifacts",
        "repo_type": "model", "path_in_repo": f"runs/{run_id}/orbitune-output.zip",
        "revision": revision, "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload), "run_id": run_id, "source_sha": "c" * 40,
        "private": True,
    }

    chunk = store.read(reference, offset=9, max_bytes=7)

    assert chunk["artifact_id"] == "orbitune-output.zip"
    assert chunk["next_offset"] == 16
    assert chunk["eof"] is False
    assert chunk["sha256"] == reference["sha256"]
    assert chunk["full_file_verified"] is True
    assert chunk["verification_method"] == "exact_revision_size_and_sha256"
    broken = {**reference, "sha256": "d" * 64}
    with pytest.raises(RuntimeError, match="checksum mismatch"):
        store.read(broken, offset=0, max_bytes=7)
    malformed = {**reference, "sha256": "D" * 64}
    with pytest.raises(ValueError, match="reference is invalid"):
        store.read(malformed, offset=0, max_bytes=7)
