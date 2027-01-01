"""Fixed entry point baked into the reviewed custom training image."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from custom_training_job import run_custom_training
from custom_training_output import protect_volume, publish_snapshot, scratch_over_limit


def run_isolated(root, runtime):
    # No code from the repository, including dependencies, may write the
    # shared Volume. Expose only disposable local storage to the child.
    protect_volume(root)
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="training-") as parent:
        os.chmod(parent, 0o711)
        scratch = Path(parent) / "out"
        overflow = False

        def stop_on_limit():
            nonlocal overflow
            overflow = overflow or scratch_over_limit(scratch)
            return overflow

        publishing = False
        try:
            result = run_custom_training("/source-store", os.environ["GPU_CONTROL_COMMIT"],
                                         os.environ["GPU_CONTROL_ENTRYPOINT"],
                                         runtime - 45, scratch, cancelled=stop_on_limit,
                                         expected_manifest_sha256=os.environ["GPU_CONTROL_MANIFEST_SHA256"],
                                         dependencies_lock=os.environ["GPU_CONTROL_DEPENDENCIES_LOCK"],
                                         expected_lock_sha256=os.environ["GPU_CONTROL_LOCK_SHA256"],
                                         run_id=os.environ["GPU_CONTROL_RUN_ID"],
                                         gpu_profile=os.environ["GPU_CONTROL_GPU_PROFILE"],
                                         wheelhouse=os.environ["GPU_CONTROL_WHEELHOUSE"])
            publishing = True
            if stop_on_limit():
                raise ValueError("output_limit")
            publish_snapshot(scratch, root, result)
            return result
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            invalid = publishing or stop_on_limit() or str(error) in {"invalid_checkpoint", "checkpoint_changed"}
            return {"state": "failed", "failure_code": "TRAINING_OUTPUT_INVALID" if invalid
                    else "TRAINING_SETUP_FAILED", "run_id": os.environ["GPU_CONTROL_RUN_ID"],
                    "source_sha": os.environ["GPU_CONTROL_COMMIT"], "gpu_profile": os.environ["GPU_CONTROL_GPU_PROFILE"],
                    "manifest_sha256": os.environ["GPU_CONTROL_MANIFEST_SHA256"],
                    "lock_sha256": os.environ["GPU_CONTROL_LOCK_SHA256"],
                    "checkpoint": None, "gpu_used": False, "output": "", "output_truncated": False}


def main():
    # Reserve time inside the provider deadline for checkpoint hashing and
    # emitting the terminal record. This is not additional billable runtime.
    runtime = int(os.environ["GPU_CONTROL_RUNTIME_SECONDS"])
    if runtime < 120:
        raise ValueError("invalid_runtime")
    expected_python = os.environ["GPU_CONTROL_PYTHON_VERSION"]
    if (expected_python not in {"3.11", "3.12"} or
            f"{sys.version_info.major}.{sys.version_info.minor}" != expected_python):
        raise ValueError("runtime_python_version_mismatch")
    result = run_isolated(Path("/output"), runtime)
    encoded = json.dumps(result, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    result_path = Path("/output/result.json")
    temp_path = result_path.with_suffix(".json.tmp")
    temp_path.write_text(encoded, encoding="utf-8")
    temp_path.replace(result_path)
    # Persist the run-scoped output snapshot with a fixed utility, never by
    # giving the training process Modal credentials.
    subprocess.run(["sync", "/output"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=10, check=True)
    print(encoded, flush=True)
    return 0 if result["state"] == "succeeded" else 1


if __name__ == "__main__":
    raise SystemExit(main())
