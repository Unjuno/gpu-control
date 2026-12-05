"""Shared fixed-origin HTTP transport for RunPod's versioned REST clients.

API-version modules keep request authorization and response normalization.
This module owns only the invariant transport mechanics and bounded JSON I/O.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request

from ..http_security import open_no_redirect, read_bounded
from ..json_object import JsonObjectError, load_json_object, load_json_value
from .runpod_errors import RunPodError


_MAX_API_RESPONSE_BYTES = 2 * 1024 * 1024


def runpod_path_without_query(path: str) -> str:
    """Validate the single-origin path and return its policy-comparison form."""

    if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
        raise RunPodError("RunPod API path must be an absolute single-origin path")
    return path.split("?", 1)[0]


class RunPodHttpTransport:
    """Send bounded JSON requests to one fixed RunPod API origin."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str,
        timeout: float,
        opener: Callable[..., Any] | None,
        response_kind: str,
        error_detail_fields: tuple[str, ...],
        trim_error_detail: bool,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise RunPodError("RunPod API key is required")
        if api_key != api_key.strip() or any(character.isspace() for character in api_key):
            raise RunPodError("RunPod API key must not contain whitespace")
        if timeout <= 0:
            raise RunPodError("RunPod HTTP timeout must be positive")
        if opener is not None and not callable(opener):
            raise RunPodError("RunPod HTTP opener must be callable")
        if response_kind not in {"value", "object"}:
            raise ValueError("RunPod response kind must be 'value' or 'object'")

        self._api_key = api_key
        self._base_url = base_url
        self._timeout = timeout
        self._opener = opener or open_no_redirect
        self._response_kind = response_kind
        self._error_detail_fields = error_detail_fields
        self._trim_error_detail = trim_error_detail

    def request(
        self,
        method: str,
        path: str,
        *,
        expected_status: int,
        body: Mapping[str, Any] | None = None,
        suppress_error_detail: bool = False,
    ) -> object | None:
        runpod_path_without_query(path)

        data = None
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "User-Agent": "gpu-control",
        }
        if body is not None:
            data = json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(f"{self._base_url}{path}", data=data, headers=headers, method=method)
        try:
            with self._opener(request, timeout=self._timeout) as response:
                status = getattr(response, "status", None)
                raw = read_bounded(response, max_bytes=_MAX_API_RESPONSE_BYTES)
        except HTTPError as exc:
            detail = self._error_detail(exc, suppress=suppress_error_detail)
            raise RunPodError(f"RunPod API returned HTTP {exc.code}{detail}") from exc
        except URLError as exc:
            raise RunPodError("RunPod API could not be reached") from exc
        except ValueError as exc:
            raise RunPodError(f"RunPod API response was rejected: {exc}") from exc

        if status != expected_status:
            raise RunPodError(f"RunPod API returned unexpected HTTP status {status}")
        if expected_status == 204:
            if raw not in {b"", None}:
                raise RunPodError("RunPod 204 response unexpectedly contained a body")
            return None
        if self._response_kind == "value":
            try:
                return load_json_value(
                    raw,
                    "RunPod API response",
                    max_bytes=_MAX_API_RESPONSE_BYTES,
                )
            except JsonObjectError as exc:
                raise RunPodError("RunPod API returned invalid JSON") from exc

        try:
            return load_json_object(
                raw,
                "RunPod API response",
                max_bytes=_MAX_API_RESPONSE_BYTES,
            )
        except JsonObjectError as exc:
            if exc.reason == "not_object":
                raise RunPodError("RunPod API returned a non-object JSON response") from exc
            raise RunPodError("RunPod API returned invalid JSON") from exc

    def _error_detail(self, error: HTTPError, *, suppress: bool) -> str:
        if suppress:
            return ""
        try:
            payload = load_json_value(
                read_bounded(error, max_bytes=_MAX_API_RESPONSE_BYTES),
                "RunPod API error response",
                max_bytes=_MAX_API_RESPONSE_BYTES,
            )
            if isinstance(payload, Mapping):
                for field in self._error_detail_fields:
                    value = payload.get(field)
                    if isinstance(value, str) and (not self._trim_error_detail or value.strip()):
                        detail = value.strip() if self._trim_error_detail else value
                        return f": {detail}"
        except (JsonObjectError, OSError, ValueError):
            pass
        return ""
