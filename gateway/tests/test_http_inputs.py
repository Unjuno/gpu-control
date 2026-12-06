"""Contracts for bounded and strict Gateway request decoding."""
import asyncio

import pytest
from starlette.requests import Request

from gpu_gateway.errors import GatewayError
from gpu_gateway.http_inputs import RequestBodyReader


def _request(body: bytes, content_type: str):
    sent = False

    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.request", "body": b"", "more_body": False}
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    scope = {
        "type": "http", "method": "POST", "path": "/",
        "headers": [(b"content-type", content_type.encode("ascii"))],
        "query_string": b"", "server": ("test", 80), "client": ("127.0.0.1", 1),
        "scheme": "http", "http_version": "1.1",
    }
    return Request(scope, receive)


@pytest.mark.parametrize(
    "payload",
    [
        b'{"x":1,"x":2}',
        b'{"x":NaN}',
        b"\xff",
    ],
)
def test_json_body_rejects_ambiguous_nonfinite_and_invalid_utf8(payload):
    reader = RequestBodyReader(128)
    with pytest.raises(GatewayError, match="Valid JSON with unique keys") as error:
        reader.parse_json_body(payload)
    assert error.value.code == "invalid_json"


def test_json_body_classifies_overflow_number_as_invalid_request():
    reader = RequestBodyReader(128)
    with pytest.raises(GatewayError, match="JSON numbers must be finite") as error:
        reader.parse_json_body(b'{"x":1e999}')
    assert error.value.code == "invalid_json_number"


def test_form_body_rejects_duplicate_fields():
    reader = RequestBodyReader(128)
    request = _request(b"scope=read&scope=run", "application/x-www-form-urlencoded")
    with pytest.raises(GatewayError, match="Duplicate form fields") as error:
        asyncio.run(reader.form_body(request))
    assert error.value.code == "invalid_form"


def test_json_body_enforces_content_type_and_byte_limit():
    reader = RequestBodyReader(4)
    with pytest.raises(GatewayError) as content_type_error:
        asyncio.run(reader.json_body(_request(b"{}", "text/plain")))
    assert content_type_error.value.code == "content_type"

    with pytest.raises(GatewayError) as size_error:
        asyncio.run(reader.json_body(_request(b"{\"x\":1}", "application/json")))
    assert size_error.value.code == "request_too_large"
