from pathlib import Path
import inspect
import subprocess
from types import SimpleNamespace

import pytest
import build_owner_training_image as builder
from build_owner_training_image import RUNTIME_FILES, owner_training_image


def test_image_contains_only_fixed_runtime_files():
    calls = []

    class Image:
        @staticmethod
        def from_registry(reference):
            calls.append(("base", reference))
            return Image()

        def run_function(self, function, **kwargs):
            calls.append(("build_step", function, kwargs))
            return self

        def add_local_file(self, source, **kwargs):
            calls.append(("file", Path(source).name, kwargs))
            return self

    owner_training_image(SimpleNamespace(Image=Image))
    assert calls[:2] == [("base", builder.BASE_IMAGE),
                         ("build_step", builder.install_git_for_runtime,
                          {"cpu": (1, 1), "memory": (1024, 1024), "timeout": 180})]
    assert [call[1] for call in calls[2:]] == list(RUNTIME_FILES)
    assert all(call[2] == {"remote_path": f"/opt/gpu-control/{call[1]}", "copy": True}
               for call in calls[2:])


def test_build_targets_existing_main_app_only_after_workspace_check(monkeypatch, tmp_path):
    calls = []
    image = SimpleNamespace(build=lambda app: calls.append(("build", app)) or "built")
    monkeypatch.setattr(builder, "owner_training_image", lambda _modal, source: image)
    class App:
        @staticmethod
        def lookup(name, **kwargs):
            calls.append(("lookup", name, kwargs))
            return "existing-app"
    workspace = SimpleNamespace(name="unjuno", hydrate=lambda: None)
    modal = SimpleNamespace(App=App, Workspace=SimpleNamespace(from_context=lambda: workspace))
    monkeypatch.delenv("MODAL_IMAGE_BUILDER_VERSION", raising=False)
    assert builder.build_reviewed_image(modal, tmp_path) == "built"
    assert builder.os.environ["MODAL_IMAGE_BUILDER_VERSION"] == builder.IMAGE_BUILDER_VERSION
    assert calls == [("lookup", "gpu-control-provider-adapter",
                      {"environment_name": "main", "create_if_missing": False}), ("build", "existing-app")]
    calls.clear()
    workspace.name = "different-workspace"
    with pytest.raises(ValueError, match="runtime_image_workspace_mismatch"):
        builder.build_reviewed_image(modal, tmp_path)
    assert calls == []


def test_builder_calls_match_the_pinned_modal_sdk(monkeypatch):
    modal = pytest.importorskip("modal")
    from modal._image import _get_image_builder_version, _Image
    inspect.signature(modal.Image.build).bind(object(), object())
    inspect.signature(modal.App.lookup).bind("gpu-control-provider-adapter",
                                             environment_name="main", create_if_missing=False)
    assert callable(modal.Workspace.from_context)
    monkeypatch.setenv("MODAL_IMAGE_BUILDER_VERSION", "2026.10")
    assert _get_image_builder_version("2026.10") == "2026.10"
    assert "runtime" in inspect.signature(modal.Sandbox.create).parameters
    inspect.signature(modal.Sandbox.create).bind("python", runtime="gvisor", block_network=True,
                                                 cpu=(1, 1), memory=(1024, 1024))
    inspect.signature(modal.Sandbox.create).bind("python", runtime="gvisor", gpu="L4",
        outbound_domain_allowlist=["github.com"], cpu=(1, 1), memory=(1024, 1024), timeout=600)
    assert "sub_path" in inspect.signature(modal.Volume.with_mount_options).parameters
    inspect.signature(modal.Volume.with_mount_options).bind(object(), sub_path="/run", read_only=True)
    assert builder.owner_training_image(modal) is not None
    monkeypatch.setenv("MODAL_IMAGE_BUILDER_VERSION", builder.IMAGE_BUILDER_VERSION)
    version = _get_image_builder_version(builder.IMAGE_BUILDER_VERSION)
    assert _Image._registry_setup_commands(builder.BASE_IMAGE, version, []) == [f"FROM {builder.BASE_IMAGE}"]


def test_build_material_comes_from_exact_commit(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    builder_path = repo / "build_owner_training_image.py"
    builder_path.write_text("reviewed builder\n")
    for name in RUNTIME_FILES:
        (repo / name).write_text(f"reviewed {name}\n")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "fixture"], check=True)
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    monkeypatch.setattr(builder, "ROOT", repo)
    monkeypatch.setattr(builder, "__file__", str(builder_path))
    (repo / RUNTIME_FILES[0]).write_text("unreviewed modification\n")
    output = tmp_path / "output"
    output.mkdir()
    builder.committed_runtime(commit, output)
    assert (output / RUNTIME_FILES[0]).read_text() == f"reviewed {RUNTIME_FILES[0]}\n"
    builder_path.write_text("unreviewed builder\n")
    with pytest.raises(ValueError, match="builder_has_uncommitted_changes"):
        builder.committed_runtime(commit, output)
    with pytest.raises(ValueError, match="source_commit_does_not_match_head"):
        builder.committed_runtime("a" * 40, output)
