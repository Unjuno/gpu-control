"""Owner-bound RunPod operations behind the authenticated provider adapter."""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any

from canonical_json import canonical_json_bytes
from provider_adapter_submission import submission_owner_binding
from provider_catalog import PROVIDER_ROUTES
import runpod_relay
from provider_runtime.lowercase_hex import is_lowercase_hex


RUNPOD_ENDPOINT_ID = PROVIDER_ROUTES["runpod_gpu"]["endpoint_id"]
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{4,128}$")


def _runpod_key() -> str:
    key = os.environ.get("RUNPOD_API_KEY", "")
    if not 20 <= len(key) <= 512 or re.search(r"[\s\x00-\x1f\x7f]", key):
        raise ValueError("runpod_not_configured")
    return key


def dispatch_runpod_operation(owner: str, arguments: dict[str, Any], submission_store) -> dict[str, Any]:
    """Validate and execute one fixed RunPod adapter operation.

    The caller must pass the owner and arguments returned by the authenticated
    Sites delegation verifier. This module owns the provider-specific request
    binding and one-use create claim; the HTTP adapter owns transport/auth.
    """
    if not isinstance(arguments, dict):
        raise ValueError("invalid_request")
    operation = arguments.get("operation")
    if operation in {"endpoint", "catalog"}:
        if set(arguments) != {"operation"}:
            raise ValueError("invalid_request")
        path = (f"/v2/serverless/{RUNPOD_ENDPOINT_ID}" if operation == "endpoint"
                else "/v2/catalog/gpus")
        status, body, _headers = runpod_relay.relay("GET", path, f"Bearer {_runpod_key()}", b"")
        return {"status": status, "body": json.loads(body)}

    required = {"operation", "run_id", "plan_fingerprint"}
    if operation == "run":
        required.add("body")
    elif operation == "receipt":
        pass
    elif operation in {"status", "cancel"}:
        required.add("job_id")
    else:
        raise ValueError("invalid_operation")
    if set(arguments) != required:
        raise ValueError("invalid_request")
    run_id = arguments.get("run_id")
    fingerprint = arguments.get("plan_fingerprint")
    if (not isinstance(run_id, str) or not is_lowercase_hex(run_id, 32) or
            not isinstance(fingerprint, str) or not is_lowercase_hex(fingerprint, 64)):
        raise ValueError("invalid_execution_binding")
    binding = {
        "owner_binding_sha256": submission_owner_binding(owner),
        "plan_fingerprint": fingerprint,
    }
    claim_key = f"runpod:{run_id}"

    if operation == "receipt":
        record = submission_store.get(claim_key)
        if not isinstance(record, dict) or any(record.get(k) != v for k, v in binding.items()):
            raise ValueError("provider_handle_mismatch")
        response = record.get("response")
        if (record.get("state") == "completed" and isinstance(response, dict) and
                isinstance(response.get("status"), int) and 200 <= response["status"] < 300 and
                isinstance(response.get("body"), dict)):
            return {"state": "completed", "response": response["body"]}
        return {"state": "pending" if record.get("state") == "claimed" else "uncertain"}

    if operation == "run":
        request_body = arguments["body"]
        expected_input = request_body.get("input") if isinstance(request_body, dict) else None
        expected_policy = request_body.get("policy") if isinstance(request_body, dict) else None
        if (not isinstance(request_body, dict) or set(request_body) != {"input", "policy"} or
                not isinstance(expected_input, dict) or
                set(expected_input) != {"schema_version", "run_id", "plan_fingerprint", "nonce",
                                        "completion_key_b64", "completion_key_id", "source_sha",
                                        "image_digest", "execution_name"} or
                expected_input.get("schema_version") != 1 or expected_input.get("run_id") != run_id or
                expected_input.get("plan_fingerprint") != fingerprint or
                expected_input.get("execution_name") != f"gpu-control-{run_id[:12]}" or
                not isinstance(expected_policy, dict) or expected_policy != {
                    "executionTimeout": 30_000, "ttl": 300_000}):
            raise ValueError("invalid_execution_binding")
        claim = {**binding, "state": "claimed", "claimed_at": int(time.time())}
        inserted = submission_store.put(claim_key, claim, skip_if_exists=True)
        record = claim if inserted else submission_store.get(claim_key)
        if not isinstance(record, dict) or any(record.get(k) != v for k, v in binding.items()):
            raise ValueError("submission_identity_conflict")
        if not inserted:
            if record.get("state") == "completed" and isinstance(record.get("response"), dict):
                return record["response"]
            raise FileExistsError("runpod_submission_already_claimed")
        try:
            status, body, _headers = runpod_relay.relay(
                "POST", runpod_relay.upstream_path(RUNPOD_ENDPOINT_ID, "run", None),
                f"Bearer {_runpod_key()}", canonical_json_bytes(request_body))
            value = json.loads(body)
            response = {"status": status, "body": value}
            job_id = value.get("id") if 200 <= status < 300 and isinstance(value, dict) else None
            if job_id is not None and (not isinstance(job_id, str) or JOB_ID.fullmatch(job_id) is None):
                raise ValueError("invalid_response")
            submission_store.put(claim_key, {**claim, "state": "completed", "job_id": job_id,
                                             "response": response})
            return response
        except Exception:
            submission_store.put(claim_key, {**claim, "state": "uncertain"})
            raise

    record = submission_store.get(claim_key)
    job_id = arguments.get("job_id")
    if (not isinstance(record, dict) or any(record.get(k) != v for k, v in binding.items()) or
            record.get("state") != "completed" or record.get("job_id") != job_id or
            not isinstance(job_id, str) or JOB_ID.fullmatch(job_id) is None):
        raise ValueError("provider_handle_mismatch")
    method = "GET" if operation == "status" else "POST"
    status, body, _headers = runpod_relay.relay(
        method, runpod_relay.upstream_path(RUNPOD_ENDPOINT_ID, operation, job_id),
        f"Bearer {_runpod_key()}", b"")
    return {"status": status, "body": json.loads(body)}
