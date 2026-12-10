"""Build the fixed Python 3.12 runtime used by owner-selected GPU Sandboxes.

This only builds an image. It does not deploy an app, enable admission, create a
Sandbox, or run repository code. Record the resulting immutable image ID in
both control planes only after reviewing and verifying the image.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
RUNTIME_FILES = (
    "custom_sandbox_entrypoint.py",
    "custom_training_job.py",
    "custom_training_plan.py",
    "custom_training_process.py",
    "custom_training_source.py",
)


def owner_training_image(modal_module):
    """Assemble only the trusted entrypoint and its local dependencies."""
    image = modal_module.Image.debian_slim(python_version="3.12").apt_install("git")
    for name in RUNTIME_FILES:
        source = ROOT / name
        if not source.is_file() or source.is_symlink():
            raise ValueError("runtime_source_missing")
        image = image.add_local_file(str(source), remote_path=f"/opt/gpu-control/{name}", copy=True)
    return image


def main():
    import modal
    with modal.enable_output():
        image = owner_training_image(modal).build()
    image_id = image.object_id
    if not isinstance(image_id, str) or not re.fullmatch(r"im-[A-Za-z0-9]{8,128}", image_id):
        raise ValueError("runtime_image_id_invalid")
    print(f"Owner training image (Python 3.12): {image_id}")


if __name__ == "__main__":
    main()
