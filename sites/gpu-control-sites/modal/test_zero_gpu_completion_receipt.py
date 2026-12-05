"""Focused contract tests for the Sites-owned ZeroGPU completion callback."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

import pytest

import provider_runtime.zero_gpu_completion_receipt as completion_receipt
from provider_runtime.zero_gpu_completion_receipt import publish_zero_gpu_completion


REQUEST_ID = f"{'a' * 32}-{'b' * 12}"


def run_and_response():
    return (
        {"id": "a" * 32, "fingerprint": "c" * 64,
         "zero_gpu_completion": {"request_id": REQUEST_ID, "capability": "d" * 64,
                                 "expires_at": 1000}},
        {"request_id": REQUEST_ID, "state": "failed", "result": {"code": "test"}},
    )


class Response:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class Opener:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def open(self, request, *, timeout):
        self.calls.append((request, timeout))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def test_callback_posts_canonical_owner_bound_receipt_to_fixed_endpoint(monkeypatch):
    run, response = run_and_response()
    requests = []
    monkeypatch.setattr(completion_receipt, "_deliver", requests.append)

    publish_zero_gpu_completion(run, REQUEST_ID, response)

    request = requests[0]
    assert request.full_url == completion_receipt._CALLBACK_URL
    assert request.get_method() == "POST"
    assert request.get_header("Content-type") == "application/json"
    assert request.get_header("Cache-control") == "no-store"
    assert json.loads(request.data) == {
        "run_id": "a" * 32,
        "plan_fingerprint": "c" * 64,
        "expires_at": 1000,
        "capability": "d" * 64,
        "receipt": response,
    }


def test_callback_ignores_nonterminal_and_mismatched_receipts():
    run, response = run_and_response()

    publish_zero_gpu_completion(run, REQUEST_ID, {**response, "state": "running"})
    publish_zero_gpu_completion(run, "f" * 32, response)
    publish_zero_gpu_completion(
        {**run, "zero_gpu_completion": {**run["zero_gpu_completion"], "capability": "bad"}},
        REQUEST_ID, response,
    )


def test_callback_retries_transient_failures_with_bounded_backoff():
    opener = Opener([URLError("temporary"), Response(503), Response(204)])
    delays = []

    request = Request(completion_receipt._CALLBACK_URL, data=b"{}", method="POST")
    completion_receipt._deliver(request, opener=opener, sleep=delays.append)

    assert len(opener.calls) == 3
    assert delays == [0.2, 0.4]


def test_callback_does_not_retry_client_errors():
    error = HTTPError(completion_receipt._CALLBACK_URL, 400, "invalid", None, None)
    opener = Opener([error])
    delays = []
    request = Request(completion_receipt._CALLBACK_URL, data=b"{}", method="POST")

    completion_receipt._deliver(request, opener=opener, sleep=delays.append)

    assert len(opener.calls) == 1
    assert delays == []


@pytest.mark.parametrize("redirect_status", [307, 308])
def test_callback_rejects_redirects_without_forwarding_capability(monkeypatch, redirect_status):
    target_calls = []
    target = HTTPServer(("127.0.0.1", 0), type("TargetHandler", (BaseHTTPRequestHandler,), {
        "do_POST": lambda self: (target_calls.append(1), self.send_response(204), self.end_headers()),
        "log_message": lambda *_args: None,
    }))
    target_thread = Thread(target=target.serve_forever, daemon=True)
    target_thread.start()
    redirect = HTTPServer(("127.0.0.1", 0), type("RedirectHandler", (BaseHTTPRequestHandler,), {
        "do_POST": lambda self: (self.send_response(redirect_status),
            self.send_header("Location", f"http://127.0.0.1:{target.server_port}/collect"),
            self.end_headers()),
        "log_message": lambda *_args: None,
    }))
    redirect_thread = Thread(target=redirect.serve_forever, daemon=True)
    redirect_thread.start()
    try:
        monkeypatch.setattr(
            completion_receipt, "_CALLBACK_URL",
            f"http://127.0.0.1:{redirect.server_port}/zerogpu/completion",
        )
        monkeypatch.setattr(
            completion_receipt, "_OPENER",
            build_opener(completion_receipt._RejectRedirects()),
        )
        run, response = run_and_response()

        publish_zero_gpu_completion(run, REQUEST_ID, response)

        assert target_calls == []
    finally:
        redirect.shutdown()
        redirect.server_close()
        redirect_thread.join(timeout=2)
        target.shutdown()
        target.server_close()
        target_thread.join(timeout=2)
