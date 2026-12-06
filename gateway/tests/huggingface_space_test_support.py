"""Shared fixtures for Hugging Face Space preflight and lifecycle tests."""
from dataclasses import dataclass

from gpu_gateway import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401
from gpu_gateway.config import Settings
from gpu_gateway._provider_runtime.huggingface_space_backend import space_contract_digest


@dataclass
class Quota:
    base: float = 300
    remaining: float = 120
    resets_at: object = None
    overquota_used: float = 0


@dataclass
class SpaceInfo:
    sha: str = "e" * 40
    sdk: str = "gradio"
    private: bool = True


class FakeApi:
    def __init__(self, quota, space_info=None):
        self.quota = quota
        self.space_info_value = space_info or SpaceInfo()
        self.calls = []

    def get_zero_gpu_quota(self, **kwargs):
        self.calls.append(kwargs)
        return self.quota

    def space_info(self, **kwargs):
        self.calls.append(kwargs)
        return self.space_info_value


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def predict(self, *args, api_name):
        self.calls.append((args, api_name))
        if not self.responses:
            raise AssertionError("unexpected Space call")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def view_api(self, **_kwargs):
        return {"named_endpoints": {
            "/evaluate": {
                "parameters": [
                    {"label": "request_id", "component": "Textbox"},
                    {"label": "parameters_json", "component": "Textbox"},
                    {"label": "source_sha", "component": "Textbox"},
                ],
                "returns": [{"label": "result", "component": "Json"}],
            },
            "/status": {
                "parameters": [{"label": "request_id", "component": "Textbox"}],
                "returns": [{"label": "result", "component": "Json"}],
            },
            "/cancel": {
                "parameters": [{"label": "request_id", "component": "Textbox"}],
                "returns": [{"label": "result", "component": "Json"}],
            },
        }, "unnamed_endpoints": {}}


def settings():
    return Settings(
        enable_huggingface_space=True,
        hf_space_read_token="hf_read_token",
        hf_artifact_repositories=("owner/private-artifacts",),
        hf_space_allowlist=("owner/approved-zero-gpu",),
    )


def run():
    digest = space_contract_digest("owner/approved-zero-gpu", "e" * 40)
    return {
        "id": "run-1",
        "fingerprint": "f" * 64,
        "started_at": 1000,
        "zero_gpu_completion": {
            "request_id": "run-1-" + "f" * 12,
            "capability": "b" * 64,
            "expires_at": 1030,
        },
        "plan": {
            "runtime_seconds": 30,
            "image_digest": digest,
            "parameters": {
                "artifact_repo_id": "owner/private-artifacts",
                "artifact_revision": "d" * 40,
                "artifact_path": "runs/" + "1" * 32 + "/orbitune-output.zip",
                "artifact_sha256": "c" * 64,
            },
            "workload_manifest": {
                "provider": "huggingface_space",
                "provider_resource_id": "owner/approved-zero-gpu",
                "source_sha": "a" * 40,
                "source_revision": "e" * 40,
                "image_digest": digest,
            },
        },
    }
