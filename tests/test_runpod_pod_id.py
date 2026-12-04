from __future__ import annotations

import ast
from pathlib import Path

import pytest

from gpu_control.providers.runpod_pod_id import encode_runpod_pod_id
from gpu_control.providers.runpod_v2 import RunPodV2Error


ROOT = Path(__file__).resolve().parents[1]
CLIENTS = (
    ROOT / "src/gpu_control/providers/runpod_v1.py",
    ROOT / "src/gpu_control/providers/runpod_v2.py",
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("pod-123", "pod-123"), ("pod/id?x", "pod%2Fid%3Fx")],
)
def test_runpod_pod_id_validation_and_path_encoding(value: str, expected: str) -> None:
    assert encode_runpod_pod_id(value, invalid_value=RunPodV2Error) == expected


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (None, "RunPod pod id is required"),
        ("  ", "RunPod pod id is required"),
        ("pod 123", "RunPod pod id must not contain whitespace"),
        (" pod-123", "RunPod pod id must not contain whitespace"),
    ],
)
def test_runpod_pod_id_validation_preserves_provider_error(value: object, message: str) -> None:
    with pytest.raises(RunPodV2Error, match=message):
        encode_runpod_pod_id(value, invalid_value=RunPodV2Error)


def test_runpod_rest_versions_share_the_pod_id_owner() -> None:
    for path in CLIENTS:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        assert not any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "_pod_id"
            for node in ast.walk(tree)
        ), path
        assert "encode_runpod_pod_id" in path.read_text(encoding="utf-8")
