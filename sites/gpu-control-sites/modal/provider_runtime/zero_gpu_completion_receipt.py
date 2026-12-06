"""Deliver bounded ZeroGPU terminal receipts to the fixed Sites callback."""
from __future__ import annotations

import json
import time
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .lowercase_hex import is_lowercase_hex


_CALLBACK_URL = "https://gpu-control-sites.unjuno.chatgpt.site/zerogpu/completion"


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, _request, _response, _code, _message, _headers, _new_url):
        return None


_OPENER = build_opener(_RejectRedirects())


def _deliver(request: Request, *, opener: Any = None,
             sleep: Callable[[float], None] = time.sleep) -> None:
    sender = _OPENER if opener is None else opener
    for attempt in range(3):
        try:
            with sender.open(request, timeout=8) as result:
                if result.status == 204 or result.status < 500:
                    return
        except HTTPError as exc:
            retry = exc.code >= 500
            exc.close()
            if not retry:
                return
        except (TimeoutError, URLError, OSError):
            pass
        if attempt < 2:
            sleep(0.2 * (2 ** attempt))


def publish_zero_gpu_completion(
    run: Mapping[str, Any], request_id: str, response: Mapping[str, Any],
) -> None:
    """Send one owner-bound terminal receipt; never forward it across redirects."""
    completion = run.get("zero_gpu_completion")
    run_id = run.get("id")
    fingerprint = run.get("fingerprint")
    if (not isinstance(completion, Mapping) or
            completion.get("request_id") != request_id or
            not isinstance(completion.get("capability"), str) or
            not is_lowercase_hex(completion["capability"], 64) or
            not is_lowercase_hex(fingerprint, 64) or
            type(completion.get("expires_at")) is not int or
            not is_lowercase_hex(run_id, 32) or
            response.get("request_id") != request_id or
            response.get("state") not in {"succeeded", "failed"}):
        return

    body = json.dumps({
        "run_id": run_id,
        "plan_fingerprint": fingerprint,
        "expires_at": completion["expires_at"],
        "capability": completion["capability"],
        "receipt": dict(response),
    }, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    request = Request(_CALLBACK_URL, data=body, headers={
        "Content-Type": "application/json", "Cache-Control": "no-store",
    }, method="POST")
    _deliver(request)
