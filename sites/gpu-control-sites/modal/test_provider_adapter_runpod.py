from __future__ import annotations

import json

import pytest

import provider_adapter_runpod
from provider_adapter_runpod import dispatch_runpod_operation
from provider_adapter_submission import submission_owner_binding


class MemoryStore:
    def __init__(self):
        self.records = {}

    def get(self, key):
        return self.records.get(key)

    def put(self, key, value, *, skip_if_exists=False):
        if skip_if_exists and key in self.records:
            return False
        self.records[key] = value
        return True


def _run_request(run_id="1" * 32, fingerprint="2" * 64):
    return {
        "operation": "run",
        "run_id": run_id,
        "plan_fingerprint": fingerprint,
        "body": {
            "input": {
                "schema_version": 1,
                "run_id": run_id,
                "plan_fingerprint": fingerprint,
                "nonce": "a" * 32,
                "completion_key_b64": "Y2FuYXJ5",
                "completion_key_id": "key-1",
                "source_sha": "3" * 40,
                "image_digest": "sha256:" + "4" * 64,
                "execution_name": f"gpu-control-{run_id[:12]}",
            },
            "policy": {"executionTimeout": 30_000, "ttl": 300_000},
        },
    }


def test_run_claims_one_exact_request_and_replays_its_saved_response(monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", "synthetic-runpod-key-for-test-only")
    store = MemoryStore()
    calls = []

    def relay(method, path, authorization, body):
        calls.append((method, path, authorization, body))
        return 200, b'{"id":"job_1234"}', {"content-type": "application/json"}

    monkeypatch.setattr(provider_adapter_runpod.runpod_relay, "relay", relay)
    request = _run_request()
    first = dispatch_runpod_operation("owner-a", request, store)
    replay = dispatch_runpod_operation("owner-a", request, store)

    assert first == replay == {"status": 200, "body": {"id": "job_1234"}}
    assert len(calls) == 1
    assert calls[0][0:3] == (
        "POST", f"/v2/{provider_adapter_runpod.RUNPOD_ENDPOINT_ID}/run",
        "Bearer synthetic-runpod-key-for-test-only",
    )
    claim = store.get("runpod:" + "1" * 32)
    assert claim["state"] == "completed"
    assert claim["owner_binding_sha256"] == submission_owner_binding("owner-a")

    receipt = dispatch_runpod_operation("owner-a", {
        "operation": "receipt", "run_id": "1" * 32, "plan_fingerprint": "2" * 64,
    }, store)
    assert receipt == {"state": "completed", "response": {"id": "job_1234"}}


def test_run_rejects_a_changed_resource_policy_before_claim_or_network(monkeypatch):
    store = MemoryStore()
    calls = []
    monkeypatch.setattr(provider_adapter_runpod.runpod_relay, "relay", lambda *args: calls.append(args))
    request = _run_request()
    request["body"]["policy"]["ttl"] = 999_999

    with pytest.raises(ValueError, match="invalid_execution_binding"):
        dispatch_runpod_operation("owner-a", request, store)

    assert store.records == {}
    assert calls == []


def test_ambiguous_create_never_reaches_provider_a_second_time(monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", "synthetic-runpod-key-for-test-only")
    store = MemoryStore()
    calls = []

    def relay(*args):
        calls.append(args)
        raise TimeoutError("synthetic timeout")

    monkeypatch.setattr(provider_adapter_runpod.runpod_relay, "relay", relay)
    request = _run_request()
    with pytest.raises(TimeoutError, match="synthetic timeout"):
        dispatch_runpod_operation("owner-a", request, store)

    with pytest.raises(FileExistsError, match="runpod_submission_already_claimed"):
        dispatch_runpod_operation("owner-a", request, store)

    assert len(calls) == 1
    assert store.get("runpod:" + "1" * 32)["state"] == "uncertain"


def test_status_requires_the_same_owner_plan_and_claimed_job(monkeypatch):
    store = MemoryStore()
    run_id = "1" * 32
    fingerprint = "2" * 64
    store.records[f"runpod:{run_id}"] = {
        "owner_binding_sha256": submission_owner_binding("owner-a"),
        "plan_fingerprint": fingerprint,
        "state": "completed",
        "job_id": "job_1234",
    }
    calls = []
    monkeypatch.setattr(provider_adapter_runpod.runpod_relay, "relay", lambda *args: calls.append(args))

    with pytest.raises(ValueError, match="provider_handle_mismatch"):
        dispatch_runpod_operation("owner-b", {
            "operation": "status", "run_id": run_id,
            "plan_fingerprint": fingerprint, "job_id": "job_1234",
        }, store)
    with pytest.raises(ValueError, match="provider_handle_mismatch"):
        dispatch_runpod_operation("owner-a", {
            "operation": "status", "run_id": run_id,
            "plan_fingerprint": fingerprint, "job_id": "job_5678",
        }, store)

    assert calls == []


def test_catalog_operation_uses_fixed_route_and_never_returns_the_key(monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", "synthetic-runpod-key-for-test-only")
    store = MemoryStore()
    calls = []

    def relay(method, path, authorization, body):
        calls.append((method, path, authorization, body))
        return 200, json.dumps({"gpu": "test"}).encode(), {}

    monkeypatch.setattr(provider_adapter_runpod.runpod_relay, "relay", relay)
    result = dispatch_runpod_operation("owner-a", {"operation": "catalog"}, store)

    assert result == {"status": 200, "body": {"gpu": "test"}}
    assert calls == [("GET", "/v2/catalog/gpus", "Bearer synthetic-runpod-key-for-test-only", b"")]
    assert "synthetic-runpod-key-for-test-only" not in json.dumps(result)
