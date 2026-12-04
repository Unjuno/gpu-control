from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from gpu_control.policy import PolicyError, load_policy, validate_against_policy
from gpu_control.validation import WorkloadRequest


SHA = "0123456789abcdef0123456789abcdef01234567"
POLICY_PATH = Path("policies/gpu-policy.yaml")


def request(*, profile: str = "cheap-24gb", runtime: int = 15, cost: str = "0.20") -> WorkloadRequest:
    return WorkloadRequest(
        target_repo="example/model",
        target_sha=SHA,
        dockerfile_path="Dockerfile",
        gpu_profile=profile,
        max_runtime_minutes=runtime,
        max_cost_usd=Decimal(cost),
    )


def test_repository_policy_matches_bundled_policy() -> None:
    assert load_policy(POLICY_PATH) == load_policy()


def test_accepts_request_within_profile_limits() -> None:
    policy = load_policy()
    effective = validate_against_policy(request(), policy)
    assert effective["gpu_count"] == 1
    assert effective["min_vram_gb"] == 24


def test_rejects_unknown_profile() -> None:
    policy = load_policy()
    with pytest.raises(PolicyError, match="unknown gpu_profile"):
        validate_against_policy(request(profile="h100-8x"), policy)


def test_rejects_runtime_above_profile_limit() -> None:
    policy = load_policy()
    with pytest.raises(PolicyError, match="runtime"):
        validate_against_policy(request(runtime=31), policy)


def test_rejects_cost_above_profile_limit() -> None:
    policy = load_policy()
    with pytest.raises(PolicyError, match="cost"):
        validate_against_policy(request(cost="0.31"), policy)


def test_fail_closed_if_gpu_count_policy_is_not_one() -> None:
    policy = load_policy()
    policy["profiles"]["cheap-24gb"]["max_gpu_count"] = 2
    with pytest.raises(PolicyError, match="exactly one"):
        validate_against_policy(request(), policy)


def test_policy_rejects_duplicate_keys(tmp_path: Path) -> None:
    path = tmp_path / "duplicate.yaml"
    path.write_text("version: 1\nversion: 1\n", encoding="utf-8")
    with pytest.raises(PolicyError, match="unique strings"):
        load_policy(path)


@pytest.mark.parametrize("version", ["true", "2", "1.0"])
def test_policy_requires_exact_integer_version(tmp_path: Path, version: str) -> None:
    path = tmp_path / "version.yaml"
    path.write_text(f"version: {version}\n", encoding="utf-8")
    with pytest.raises(PolicyError, match="version must be integer 1"):
        load_policy(path)


def test_policy_rejects_non_string_mapping_keys(tmp_path: Path) -> None:
    path = tmp_path / "key.yaml"
    path.write_text("version: 1\n1: value\n", encoding="utf-8")
    with pytest.raises(PolicyError, match="unique strings"):
        load_policy(path)


def test_policy_rejects_duplicate_keys_after_yaml_merge(tmp_path: Path) -> None:
    path = tmp_path / "merged-duplicate.yaml"
    path.write_text(
        "base: &base\n  version: 1\n<<: *base\nversion: 1\n",
        encoding="utf-8",
    )
    with pytest.raises(PolicyError, match="unique strings"):
        load_policy(path)


def test_policy_read_is_bounded(tmp_path: Path) -> None:
    path = tmp_path / "large.yaml"
    path.write_text("#" + "x" * 262_144, encoding="utf-8")
    with pytest.raises(PolicyError, match="256 KiB"):
        load_policy(path)


def test_policy_read_is_bounded_in_bytes_for_multibyte_text(tmp_path: Path) -> None:
    path = tmp_path / "large-utf8.yaml"
    path.write_bytes(("#" + "あ" * 100_000).encode("utf-8"))
    with pytest.raises(PolicyError, match="256 KiB"):
        load_policy(path)


def test_policy_rejects_invalid_utf8(tmp_path: Path) -> None:
    path = tmp_path / "invalid-utf8.yaml"
    path.write_bytes(b"version: 1\n\xff")
    with pytest.raises(PolicyError, match="valid UTF-8"):
        load_policy(path)


def test_policy_validation_rejects_non_mapping_input() -> None:
    with pytest.raises(PolicyError, match="must contain a mapping"):
        validate_against_policy(request(), [])  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("max_gpu_count", "true"),
        ("max_runtime_minutes", "true"),
        ("min_vram_gb", "true"),
        ("max_runtime_minutes", "1.0"),
    ],
)
def test_policy_rejects_non_integer_resource_limits(field: str, value: str) -> None:
    policy = load_policy()
    policy["profiles"]["cheap-24gb"][field] = yaml.safe_load(value)
    with pytest.raises(PolicyError, match="positive integer"):
        validate_against_policy(request(), policy)


def test_policy_rejects_boolean_cost_limit() -> None:
    policy = load_policy()
    policy["profiles"]["cheap-24gb"]["max_cost_usd"] = True
    with pytest.raises(PolicyError, match="invalid decimal"):
        validate_against_policy(request(), policy)
