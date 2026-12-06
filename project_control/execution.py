"""Run owner-selected Project Checks source inside the trusted CPU container."""

from __future__ import annotations

import math
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import tempfile
import time

from gpu_control.container_runtime import container_hardening_args
from gpu_control.hex import LOWERCASE_SHA256_PATTERN
from project_control.errors import require
from project_control.input_json import load_json


ROOT = Path(__file__).resolve().parent
_SHA256 = re.compile(LOWERCASE_SHA256_PATTERN)


def clean_environment():
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/tmp", "LANG": "C.UTF-8"}


def container_args(image, name):
    require(_SHA256.fullmatch(image), "resolved_image_required")
    return ["docker", "create", "--name", name, *container_hardening_args(),
            "--log-driver", "none", "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m", image]


def bounded_process(argv, seconds=30, limit=65536):
    process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=clean_environment())
    outputs = {"stdout": bytearray(), "stderr": bytearray()}
    deadline = time.monotonic() + seconds
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, "stdout")
            selector.register(process.stderr, selectors.EVENT_READ, "stderr")
            while selector.get_map():
                require(time.monotonic() < deadline, "container_timeout")
                for key, _ in selector.select(0.1):
                    chunk = os.read(key.fileobj.fileno(), 4096)
                    if not chunk:
                        selector.unregister(key.fileobj)
                    else:
                        outputs[key.data].extend(chunk)
                        require(sum(map(len, outputs.values())) <= limit, "container_output_limit")
        return process.wait(timeout=max(0.1, deadline - time.monotonic())), bytes(outputs["stdout"])
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()
        process.stderr.close()


def execute(source, name, entry):
    env = clean_environment()
    # Materialize only reviewed control files plus validated source into a fresh
    # build context. COPY never executes target code and needs no host mount.
    with tempfile.TemporaryDirectory(prefix="gpu-check-build-") as directory:
        context = Path(directory)
        for fixed in ("Dockerfile", "run.py"):
            shutil.copyfile(ROOT / "container" / fixed, context / fixed)
        source = Path(source)
        require(source.is_dir() and not source.is_symlink(), "invalid_staging_directory")
        entries = list(source.rglob("*"))
        require(len(entries) <= 200, "too_many_source_entries")
        require(all(not path.is_symlink() and (path.is_dir() or path.is_file()) for path in entries), "regular_source_only")
        require(sum(path.stat().st_size for path in entries if path.is_file()) <= 1048576, "source_context_too_large")
        shutil.copytree(source, context / "source")
        built = subprocess.run(["docker", "build", "--pull", "-q", "-t", name, str(context)],
                               env=env, capture_output=True, text=True, timeout=180)
        require(built.returncode == 0, "trusted_image_build_failed")
    image = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", name], env=env, timeout=10, text=True).strip()
    started = time.monotonic()
    try:
        subprocess.run(container_args(image, name), env=env, check=True, capture_output=True, timeout=10)
        code, raw = bounded_process(["docker", "start", "--attach", name])
        require(code == 0, "project_check_failed")
        value = load_json(raw)
        require(isinstance(value, dict) and value.get("check") == entry["check"] and value.get("gpu_used") is False and value.get("status") == "passed", "invalid_check_output")
        require(isinstance(value.get("metrics"), dict), "check_metrics_required")
        metrics = {key: value for key, value in value["metrics"].items()
                   if re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,31}", key)
                   and type(value) in (int, float) and abs(value) < 1e100 and math.isfinite(value)}
        require(len(metrics) <= 32, "too_many_metrics")
        return {"values": metrics, "image_id": image,
                "elapsed_seconds": round(time.monotonic() - started, 3)}
    finally:
        subprocess.run(["docker", "rm", "-f", name], env=env, capture_output=True, timeout=15)
