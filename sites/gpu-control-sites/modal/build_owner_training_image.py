"""Build the fixed Python 3.12 runtime used by owner-selected GPU Sandboxes.

This only builds an image. It does not deploy an app, enable admission, create a
Sandbox, or run repository code. Record the resulting immutable image ID in
both control planes only after reviewing and verifying the image.
"""
import argparse
import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE_IMAGE = "python:3.12-slim@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f"
IMAGE_BUILDER_VERSION = "2025.06"
RUNTIME_FILES = (
    "custom_sandbox_entrypoint.py",
    "custom_training_job.py",
    "custom_training_output.py",
    "custom_training_plan.py",
    "custom_training_process.py",
    "custom_training_source.py",
)


def install_git_for_runtime():
    """Run one bounded, noninteractive OS-package install in the builder."""
    import subprocess
    env = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
           "DEBIAN_FRONTEND": "noninteractive", "LC_ALL": "C"}
    subprocess.run(["apt-get", "update"], env=env, check=True, timeout=60)
    subprocess.run(["apt-get", "install", "-y", "--no-install-recommends", "git"],
                   env=env, check=True, timeout=90)
    subprocess.run(["apt-get", "clean"], env=env, check=True, timeout=10)


def owner_training_image(modal_module, source_root=ROOT):
    """Assemble only the trusted entrypoint and its local dependencies."""
    image = modal_module.Image.from_registry(BASE_IMAGE).run_function(
        install_git_for_runtime, cpu=(1, 1), memory=(1024, 1024), timeout=180)
    for name in RUNTIME_FILES:
        source = source_root / name
        if not source.is_file() or source.is_symlink():
            raise ValueError("runtime_source_missing")
        image = image.add_local_file(str(source), remote_path=f"/opt/gpu-control/{name}", copy=True)
    return image


def build_reviewed_image(modal_module, source_root):
    """Build only in the intended workspace and existing main adapter app."""
    workspace = modal_module.Workspace.from_context()
    workspace.hydrate()
    if workspace.name != "unjuno":
        raise ValueError("runtime_image_workspace_mismatch")
    # Keep registry setup on the reviewed builder behavior without changing
    # Workspace settings or accepting an inherited, older builder override.
    os.environ["MODAL_IMAGE_BUILDER_VERSION"] = IMAGE_BUILDER_VERSION
    app = modal_module.App.lookup("gpu-control-provider-adapter", environment_name="main",
                                  create_if_missing=False)
    return owner_training_image(modal_module, source_root).build(app)


def committed_runtime(commit, destination):
    """Materialize exactly the committed code and verify the running builder."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit or ""):
        raise ValueError("full_source_commit_required")
    root = Path(subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--show-toplevel"], text=True).strip())
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if head != commit:
        raise ValueError("source_commit_does_not_match_head")
    relative = ROOT.relative_to(root)
    files = (Path(__file__).name, *RUNTIME_FILES)
    digests = {}
    for name in files:
        path = (relative / name).as_posix()
        data = subprocess.check_output(["git", "-C", str(root), "show", f"{commit}:{path}"])
        if not data or len(data) > 1024 * 1024:
            raise ValueError("runtime_source_invalid")
        if name == Path(__file__).name:
            if Path(__file__).read_bytes() != data:
                raise ValueError("builder_has_uncommitted_changes")
        else:
            (destination / name).write_bytes(data)
        digests[name] = hashlib.sha256(data).hexdigest()
    return digests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True, help="Reviewed, full 40-character source commit at HEAD")
    args = parser.parse_args()
    import modal
    with tempfile.TemporaryDirectory(prefix="gpu-control-image-") as temp:
        source = Path(temp)
        digests = committed_runtime(args.commit, source)
        with modal.enable_output():
            image = build_reviewed_image(modal, source)
    image_id = image.object_id
    if not isinstance(image_id, str) or not re.fullmatch(r"im-[A-Za-z0-9]{8,128}", image_id):
        raise ValueError("runtime_image_id_invalid")
    print(f"Owner training image (Python 3.12): {image_id}")
    print(f"Source commit: {args.commit}")
    for name, digest in digests.items():
        print(f"{name} sha256:{digest}")


if __name__ == "__main__":
    main()
