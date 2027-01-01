"""Approved private-artifact Orbitune evaluation contract for a ZeroGPU Space.

Deploy this source only after vendoring the audited Orbitune package at the
registered commit. The Space receives a separate read-only Hub token; it never
receives the worker's artifact write token.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import threading
import time
import zipfile

import gradio as gr
from huggingface_hub import hf_hub_download
import spaces
import torch

from orbitune.model import OrbituneGPT


SOURCE_SHA = "44a1b806160ab5bc721a370d034a6dfcb28f27a8"
REQUEST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}-[0-9a-f]{12}$")
REVISION_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
PATH_RE = re.compile(r"^runs/[0-9a-f]{32}/orbitune-output\.zip$")
MAX_BUNDLE_BYTES = 67 * 1024 * 1024
MAX_CHECKPOINT_BYTES = 64 * 1024 * 1024
MAX_JSON_BYTES = 1024 * 1024
_RESULTS: dict[str, dict] = {}
_LOCK = threading.Lock()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_training_bundle(bundle: Path) -> tuple[bytes, dict]:
    """Accept only the bounded four-file archive written by the Kaggle publisher."""
    prefix = "gpu-control-output/"
    limits = {prefix + name: MAX_JSON_BYTES for name in
              ("result.json", "training-config.json", "evaluation.json")}
    limits[prefix + "checkpoint.pt"] = MAX_CHECKPOINT_BYTES
    # Check the fixed-size directory before ZipFile allocates per-entry objects.
    # The trusted publisher emits no comments, extra fields, ZIP64 or split disks.
    directory_bytes = sum(46 + len(name) for name in limits)
    with bundle.open("rb") as raw:
        size = raw.seek(0, os.SEEK_END)
        if not 22 + directory_bytes < size <= MAX_BUNDLE_BYTES:
            raise ValueError("ARTIFACT_SIZE_INVALID")
        raw.seek(-22, os.SEEK_END)
        end = struct.unpack("<4s4H2IH", raw.read(22))
        if end != (b"PK\x05\x06", 0, 0, 4, 4, directory_bytes, size - 22 - directory_bytes, 0):
            raise ValueError("ARTIFACT_DIRECTORY_INVALID")
        # ZipFile also looks for an optional ZIP64 locator before the trailer.
        raw.seek(-42, os.SEEK_END)
        if raw.read(4) == b"PK\x06\x07":
            raise ValueError("ARTIFACT_DIRECTORY_INVALID")
        with zipfile.ZipFile(raw) as archive:
            files = archive.infolist()
            if len(files) != len(limits) or {i.filename for i in files} != set(limits):
                raise ValueError("ARTIFACT_LAYOUT_INVALID")
            total = 0
            for info in files:
                if (info.orig_filename != info.filename or info.is_dir() or info.extra or
                        info.comment or info.flag_bits or info.external_attr & 0x10 or
                        not stat.S_ISREG(info.external_attr >> 16) or
                        info.compress_type != zipfile.ZIP_STORED or info.compress_size != info.file_size or
                        not 0 < info.file_size <= limits[info.filename]):
                    raise ValueError("ARTIFACT_MEMBER_INVALID")
                total += info.file_size
            if total > MAX_BUNDLE_BYTES:
                raise ValueError("ARTIFACT_SIZE_INVALID")
            values = {}
            for info in files:
                with archive.open(info) as member:
                    data = member.read(info.file_size + 1)
                    if len(data) != info.file_size or member.read(1):
                        raise ValueError("ARTIFACT_MEMBER_INVALID")
                    if info.filename in (prefix + "result.json", prefix + "checkpoint.pt"):
                        values[info.filename] = data
    result = json.loads(values[prefix + "result.json"].decode("utf-8"))
    if (not isinstance(result, dict) or result.get("status") != "succeeded" or
            result.get("exit_status") != 0 or result.get("steps") != 100):
        raise ValueError("ARTIFACT_RESULT_INVALID")
    return values[prefix + "checkpoint.pt"], result


def _parameters(parsed: dict) -> dict[str, str]:
    expected = {"artifact_repo_id", "artifact_revision", "artifact_path", "artifact_sha256"}
    allowed_repo = os.environ.get("GPU_CONTROL_HF_ARTIFACT_REPO", "")
    if (not allowed_repo or not isinstance(parsed, dict) or set(parsed) != expected or
            not all(isinstance(v, str) for v in parsed.values()) or
            parsed.get("artifact_repo_id") != allowed_repo or
            REVISION_RE.fullmatch(parsed.get("artifact_revision", "")) is None or
            PATH_RE.fullmatch(parsed.get("artifact_path", "")) is None or
            SHA256_RE.fullmatch(parsed.get("artifact_sha256", "")) is None):
        raise gr.Error("INVALID_ARTIFACT_REFERENCE")
    return parsed


def _batch(model: OrbituneGPT, device: torch.device) -> tuple[torch.Tensor, torch.Tensor]:
    generator = torch.Generator(device="cpu").manual_seed(71112)
    values = torch.randint(
        0, model.config.vocab_size, (8, model.config.max_seq_len + 1), generator=generator,
    )
    return values[:, :-1].to(device), values[:, 1:].to(device)


def _claim(value: dict) -> bool:
    # No redirects or automatic retries. A lost response may already have
    # consumed the only permitted claim for this run.
    conn = http.client.HTTPSConnection("gpu-control-sites.unjuno.chatgpt.site", timeout=5)
    try:
        body = json.dumps(value, separators=(",", ":"), allow_nan=False).encode("ascii")
        conn.request("POST", "/internal/hf/orbitune-claim", body=body,
                     headers={"Content-Type": "application/json", "Cache-Control": "no-store"})
        response = conn.getresponse()
        return response.status == 200 and response.read(64) == b'{"accepted":true}'
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        conn.close()


def evaluate(request_id: str, parameters_json: str, source_sha: str) -> dict:
    """The only Gradio evaluation entry point runs on the CPU."""
    try:
        if (not isinstance(request_id, str) or source_sha != SOURCE_SHA or
                not isinstance(parameters_json, str) or len(parameters_json) > 2048):
            raise ValueError()
        value = json.loads(parameters_json)
        if (not isinstance(value, dict) or set(value) != {
                "artifact", "expires_at", "run_id", "fingerprint", "revision", "proof", "runtime_seconds"} or
                not all(isinstance(value[k], str) for k in ("run_id", "fingerprint", "revision", "proof")) or
                not re.fullmatch("[a-f0-9]{32}", value["run_id"]) or
                not SHA256_RE.fullmatch(value["fingerprint"]) or not SHA256_RE.fullmatch(value["proof"]) or
                not REVISION_RE.fullmatch(value["revision"]) or type(value["expires_at"]) is not int or
                not int(time.time()) < value["expires_at"] <= int(time.time()) + 600 or
                type(value["runtime_seconds"]) is not int or not 1 <= value["runtime_seconds"] <= 60 or
                request_id != value["run_id"] + "-" + value["fingerprint"][:12]):
            raise ValueError()
        parameters = _parameters(value["artifact"])
    except (ValueError, TypeError, RecursionError):
        raise gr.Error("INVALID_EVALUATION_REQUEST") from None
    if not _claim(value):
        raise gr.Error("EXECUTION_NOT_AUTHORIZED")
    with _LOCK:
        existing = _RESULTS.get(request_id)
        if existing is not None:
            return existing
        _RESULTS[request_id] = {"request_id": request_id, "state": "running"}
    try:
        response = _evaluate_gpu(request_id, parameters, value["runtime_seconds"])
    except Exception:
        # The invocation may have crossed the provider boundary.
        response = {"request_id": request_id, "state": "unknown"}
    with _LOCK:
        _RESULTS[request_id] = response
    return response


def _duration(request_id, parameters, seconds):
    if type(seconds) is not int or not 1 <= seconds <= 60:
        raise ValueError("INVALID_RUNTIME")
    return seconds


@spaces.GPU(duration=_duration, size="large")
def _evaluate_gpu(request_id: str, parameters: dict, seconds: int) -> dict:
    started = time.perf_counter()
    try:
        token = os.environ.get("HF_READ_TOKEN", "")
        if not token:
            raise RuntimeError("READ_TOKEN_UNAVAILABLE")
        bundle = Path(hf_hub_download(
            repo_id=parameters["artifact_repo_id"],
            filename=parameters["artifact_path"], repo_type="model",
            revision=parameters["artifact_revision"], token=token,
        ))
        if (not bundle.is_file() or bundle.stat().st_size > MAX_BUNDLE_BYTES or
                _sha256(bundle) != parameters["artifact_sha256"]):
            raise RuntimeError("ARTIFACT_INTEGRITY_FAILED")
        checkpoint_bytes, training_result = _read_training_bundle(bundle)
        if (training_result.get("source_sha") != SOURCE_SHA or
                hashlib.sha256(checkpoint_bytes).hexdigest() !=
                training_result.get("checkpoint_sha256")):
            raise RuntimeError("CHECKPOINT_IDENTITY_INVALID")
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "checkpoint.pt"
            checkpoint.write_bytes(checkpoint_bytes)
            device = torch.device("cuda")
            if not torch.cuda.is_available():
                raise RuntimeError("GPU_NOT_ALLOCATED")
            model = OrbituneGPT.load_checkpoint(checkpoint, map_location="cpu").to(device).eval()
            inputs, targets = _batch(model, device)
            with torch.no_grad():
                _logits, loss = model(inputs, targets)
            assert loss is not None
            torch.cuda.synchronize()
            elapsed = time.perf_counter() - started
            response = {
                "request_id": request_id, "state": "succeeded",
                "result": {
                    "score": float(loss.item()), "device": torch.cuda.get_device_name(0),
                    "gpu_used": True, "exit_code": 0,
                    "checksum": training_result["checkpoint_sha256"],
                    "runtime_seconds": elapsed,
                },
            }
    except Exception:
        response = {"request_id": request_id, "state": "failed"}
    return response


def status(request_id: str) -> dict:
    if REQUEST_RE.fullmatch(request_id or "") is None:
        raise gr.Error("INVALID_REQUEST_IDENTITY")
    with _LOCK:
        # This in-memory journal is lost on a Space restart. Missing evidence
        # cannot establish that a prior GPU evaluation failed or stopped.
        return _RESULTS.get(request_id, {"request_id": request_id, "state": "unknown"})


def cancel(request_id: str) -> dict:
    if REQUEST_RE.fullmatch(request_id or "") is None:
        raise gr.Error("INVALID_REQUEST_IDENTITY")
    with _LOCK:
        current = _RESULTS.get(request_id)
        if current is None:
            current = {"request_id": request_id, "state": "unknown"}
        return current


with gr.Blocks() as demo:
    gr.Markdown("GPU Control approved Orbitune evaluation endpoint")
    request = gr.Textbox(label="request_id", visible=False)
    parameters = gr.Textbox(label="parameters_json", visible=False)
    source = gr.Textbox(label="source_sha", visible=False)
    output = gr.JSON(label="result")
    gr.Button("Evaluate", visible=False).click(
        evaluate, [request, parameters, source], output, api_name="evaluate",
    )
    gr.Button("Status", visible=False).click(status, request, output, api_name="status")
    gr.Button("Cancel", visible=False).click(cancel, request, output, api_name="cancel")


if __name__ == "__main__":
    demo.launch()

