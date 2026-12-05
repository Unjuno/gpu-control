from __future__ import annotations

import io
import json
from urllib.error import HTTPError

import pytest

from gpu_control.providers import runpod_live_gate
from gpu_control.providers.runpod_v2 import (
    RUNPOD_V2_BASE_URL,
    RunPodV2Error,
    RunPodV2HttpClient,
)
from conftest import issue_live_permit_for_plan
from runpod_v2_test_support import make_plan


def test_http_client_rejects_invalid_cloud_before_request() -> None:
    with pytest.raises(RunPodV2Error, match="cloud must be SECURE or COMMUNITY"):
        RunPodV2HttpClient("secret-token").list_gpu_types(cloud=[])  # type: ignore[arg-type]


@pytest.mark.parametrize("count", [True, 0, 1.0])
def test_list_gpu_types_rejects_invalid_count_before_request(count: object) -> None:
    with pytest.raises(RunPodV2Error, match="count must be a positive integer"):
        RunPodV2HttpClient("secret-token").list_gpu_types(count=count)  # type: ignore[arg-type]


class FakeResponse:
    def __init__(self, status: int, payload: object | None = None) -> None:
        self.status = status
        self._raw = b"" if payload is None else json.dumps(payload).encode("utf-8")

    def __enter__(self):  # type: ignore[no-untyped-def]
        return self

    def __exit__(self, exc_type, exc, tb):  # type: ignore[no-untyped-def]
        return False

    def read(self, size: int = -1) -> bytes:
        return self._raw if size < 0 else self._raw[:size]


class FakeRawResponse(FakeResponse):
    def __init__(self, status: int, raw: bytes) -> None:
        self.status = status
        self._raw = raw


def test_http_client_uses_fixed_origin_bearer_auth_and_v2_paths() -> None:
    calls = []
    responses = iter(
        [
            FakeResponse(200, {"gpus": []}),
            FakeResponse(201, {"id": "pod-123"}),
            FakeResponse(200, {"id": "pod-123", "status": "RUNNING"}),
            FakeResponse(200, {"id": "pod-123", "status": "EXITED"}),
            FakeResponse(204),
        ]
    )

    def opener(request, timeout):  # type: ignore[no-untyped-def]
        calls.append((request, timeout))
        return next(responses)

    client = RunPodV2HttpClient("secret-token", timeout=3.0, opener=opener)
    client.list_gpu_types()
    value = make_plan()
    client.create_pod(
        {"name": "test"},
        plan=value,
        live_permit=issue_live_permit_for_plan(value),
    )
    client.get_pod("pod-123")
    client.transition_pod("pod-123", "stop")
    client.terminate_pod("pod-123")

    urls = [request.full_url for request, _ in calls]
    assert urls == [
        f"{RUNPOD_V2_BASE_URL}/catalog/gpus?include=AVAILABILITY&product=POD&count=1&cloud=SECURE",
        f"{RUNPOD_V2_BASE_URL}/pods",
        f"{RUNPOD_V2_BASE_URL}/pods/pod-123",
        f"{RUNPOD_V2_BASE_URL}/pods/pod-123/action",
        f"{RUNPOD_V2_BASE_URL}/pods/pod-123",
    ]
    assert [request.get_method() for request, _ in calls] == ["GET", "POST", "GET", "POST", "DELETE"]
    assert all(timeout == 3.0 for _, timeout in calls)
    assert all(request.get_header("Authorization") == "Bearer secret-token" for request, _ in calls)
    stop_body = json.loads(calls[3][0].data.decode("utf-8"))
    assert stop_body == {"action": "stop"}


def test_v2_http_client_rejects_duplicate_response_fields() -> None:
    client = RunPodV2HttpClient(
        "secret-token",
        opener=lambda *args, **kwargs: FakeRawResponse(200, b'{"gpus":[],"gpus":[]}'),
    )
    with pytest.raises(RunPodV2Error, match="invalid JSON"):
        client.list_gpu_types()


def test_v2_http_client_preserves_non_object_response_error() -> None:
    client = RunPodV2HttpClient(
        "secret-token",
        opener=lambda *args, **kwargs: FakeResponse(200, []),
    )
    with pytest.raises(RunPodV2Error, match="non-object JSON response"):
        client.list_gpu_types()


def test_parked_http_client_rejects_raw_create_without_network_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runpod_live_gate, "RUNPOD_LIVE_ALLOCATION_ENABLED", False)
    calls = []
    client = RunPodV2HttpClient("secret-token", opener=lambda *args, **kwargs: calls.append(args))

    with pytest.raises(runpod_live_gate.RunPodLiveDisabledError, match="parked"):
        client.create_pod({"name": "unapproved"})

    assert calls == []


def test_http_client_rejects_queued_pod_response_when_queue_is_not_requested() -> None:
    def opener(request, timeout):  # type: ignore[no-untyped-def]
        assert request.full_url == f"{RUNPOD_V2_BASE_URL}/pods"
        assert request.get_method() == "POST"
        body = json.loads(request.data.decode("utf-8"))
        assert "queue" not in body
        return FakeResponse(202, {"id": "queued-pod", "status": "QUEUED"})

    client = RunPodV2HttpClient("secret-token", opener=opener)
    value = make_plan()
    with pytest.raises(RunPodV2Error, match="unexpected HTTP status 202"):
        client.create_pod(
            {"name": "test"},
            plan=value,
            live_permit=issue_live_permit_for_plan(value),
        )


@pytest.mark.parametrize("action", ["start", "restart"])
def test_unowned_pod_cannot_be_started_or_restarted(action: str) -> None:
    client = RunPodV2HttpClient("secret-token", opener=lambda *args, **kwargs: pytest.fail("network call"))

    with pytest.raises(RunPodV2Error, match="authorized owned-Pod lifecycle path"):
        client.transition_pod("unowned-pod", action)

    with pytest.raises(RunPodV2Error, match="authorized owned-Pod lifecycle path"):
        client._request(
            "POST",
            "/pods/unowned-pod/action",
            expected_status=200,
            body={"action": action},
        )


def test_http_client_requires_factory_issued_permit_for_create() -> None:
    calls = []
    client = RunPodV2HttpClient("secret-token", opener=lambda *args, **kwargs: calls.append(args))
    value = make_plan()
    genuine = issue_live_permit_for_plan(value)
    forged = type(genuine)(**genuine.__dict__)

    with pytest.raises(RunPodV2Error, match="not issued by authorize_live_plan"):
        client.create_pod({"name": "unapproved"}, plan=value, live_permit=forged)
    with pytest.raises(RunPodV2Error, match="not issued by authorize_live_plan"):
        client._request(
            "POST",
            "/pods",
            expected_status=201,
            body={"name": "unapproved"},
            plan=value,
            live_permit=forged,
        )

    assert calls == []


def test_http_errors_do_not_leak_api_key() -> None:
    body = io.BytesIO(json.dumps({"detail": "access denied"}).encode("utf-8"))

    def opener(request, timeout):  # type: ignore[no-untyped-def]
        raise HTTPError(request.full_url, 403, "Forbidden", {}, body)

    client = RunPodV2HttpClient("super-secret-api-key", opener=opener)
    with pytest.raises(RunPodV2Error) as exc_info:
        client.get_pod("pod-123")

    message = str(exc_info.value)
    assert "HTTP 403" in message
    assert "access denied" in message
    assert "super-secret-api-key" not in message


def test_v2_http_error_does_not_surface_v1_only_message_field() -> None:
    body = io.BytesIO(json.dumps({"message": "v1 detail"}).encode("utf-8"))

    def opener(request, timeout):  # type: ignore[no-untyped-def]
        raise HTTPError(request.full_url, 400, "Bad Request", {}, body)

    client = RunPodV2HttpClient("secret-token", opener=opener)
    with pytest.raises(RunPodV2Error) as exc_info:
        client.get_pod("pod-123")
    assert str(exc_info.value) == "RunPod API returned HTTP 400"


def test_secret_bearing_create_suppresses_reflected_provider_detail() -> None:
    reflected_secret = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
    body = io.BytesIO(
        json.dumps({"detail": f"invalid env GPU_CONTROL_COMPLETION_KEY_B64={reflected_secret}"}).encode("utf-8")
    )

    def opener(request, timeout):  # type: ignore[no-untyped-def]
        raise HTTPError(request.full_url, 400, "Bad Request", {}, body)

    value = make_plan()
    client = RunPodV2HttpClient("super-secret-api-key", opener=opener)
    with pytest.raises(RunPodV2Error) as exc_info:
        client.create_pod(
            {"env": {"GPU_CONTROL_COMPLETION_KEY_B64": reflected_secret}},
            plan=value,
            live_permit=issue_live_permit_for_plan(value),
        )

    message = str(exc_info.value)
    assert message == "RunPod API returned HTTP 400"
    assert reflected_secret not in message


def test_client_rejects_arbitrary_actions_and_bad_identifiers_without_network() -> None:
    calls = 0

    def opener(request, timeout):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        raise AssertionError("network should not be reached")

    client = RunPodV2HttpClient("secret", opener=opener)
    with pytest.raises(RunPodV2Error, match="unsupported"):
        client.transition_pod("pod-123", "shell")
    with pytest.raises(RunPodV2Error, match="whitespace"):
        client.get_pod("pod 123")
    assert calls == 0
