"""Tests for the provider-source proof used after ambiguous Kaggle pushes."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from provider_runtime.kaggle_source_reconciliation import (
    _metadata_projection, verify_kaggle_provider_source,
)


def metadata(**changes):
    value = {
        "id": "owner/model", "title": "model", "code_file": "train.py",
        "language": "python", "kernel_type": "script", "machine_shape": "NvidiaTeslaT4",
        "is_private": True, "enable_gpu": True, "enable_tpu": False,
        "enable_internet": False, "docker_image": "", "dataset_sources": [],
        "competition_sources": [], "kernel_sources": [], "model_sources": [],
    }
    return value | changes


def staged_run(tmp_path: Path):
    stage = tmp_path / "run-1"
    stage.mkdir()
    (stage / "train.py").write_text("print('approved')\n", encoding="utf-8")
    (stage / "kernel-metadata.json").write_text(
        json.dumps(metadata()), encoding="utf-8",
    )
    return stage, {"kernel": "owner/model", "stage": str(stage)}


def test_metadata_projection_normalizes_provider_boolean_strings():
    approved = _metadata_projection(metadata())
    remote = _metadata_projection(metadata(
        is_private="true", enable_gpu="true", enable_internet="true",
    ))

    assert approved["enable_internet"] is False
    assert remote["enable_internet"] is True
    assert remote != approved


@pytest.mark.parametrize("invalid, message", [
    (metadata(docker_image="custom:latest"), "custom image"),
    (metadata(enable_internet=1), "boolean"),
    (metadata(dataset_sources=[1]), "sources"),
])
def test_metadata_projection_rejects_unsafe_or_malformed_values(invalid, message):
    with pytest.raises(RuntimeError, match=message):
        _metadata_projection(invalid)


def test_source_verification_binds_exact_provider_version_and_cleans_temp_tree(tmp_path):
    stage, prepared = staged_run(tmp_path)
    calls = []

    def command(*argv):
        calls.append(argv)
        destination = Path(argv[argv.index("-p") + 1])
        (destination / "train.py").write_text(
            (stage / "train.py").read_text(encoding="utf-8"), encoding="utf-8",
        )
        (destination / "kernel-metadata.json").write_text(
            (stage / "kernel-metadata.json").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0)

    verify_kaggle_provider_source(prepared, 9, command=command)

    assert calls[0][:3] == ("kernels", "pull", "owner/model/9")
    assert list(stage.glob(".provider-source-*")) == []


def test_source_verification_fails_closed_on_pull_error_and_cleans_temp_tree(tmp_path):
    stage, prepared = staged_run(tmp_path)
    destinations = []

    def command(*argv):
        destinations.append(Path(argv[argv.index("-p") + 1]))
        return SimpleNamespace(returncode=1)

    with pytest.raises(RuntimeError, match="source download failed"):
        verify_kaggle_provider_source(prepared, 9, command=command)

    assert len(destinations) == 1
    assert not destinations[0].exists()
    assert list(stage.glob(".provider-source-*")) == []


@pytest.mark.parametrize("mutation, message", [
    ("script", "source does not match"),
    ("metadata", "metadata does not match"),
    ("symlink", "contains a symlink"),
])
def test_source_verification_rejects_provider_drift_and_cleans_temp_tree(
        tmp_path, mutation, message):
    stage, prepared = staged_run(tmp_path)

    def command(*argv):
        destination = Path(argv[argv.index("-p") + 1])
        if mutation == "symlink":
            (destination / "train.py").symlink_to(stage / "train.py")
        else:
            (destination / "train.py").write_text(
                "print('different')\n" if mutation == "script" else
                (stage / "train.py").read_text(encoding="utf-8"), encoding="utf-8",
            )
            (destination / "kernel-metadata.json").write_text(
                json.dumps(metadata(enable_internet=True)) if mutation == "metadata" else
                (stage / "kernel-metadata.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        return SimpleNamespace(returncode=0)

    with pytest.raises(RuntimeError, match=message):
        verify_kaggle_provider_source(prepared, 9, command=command)

    assert list(stage.glob(".provider-source-*")) == []
