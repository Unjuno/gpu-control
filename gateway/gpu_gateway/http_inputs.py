"""Bounded, strict request-body decoding shared by Gateway HTTP routes."""
from __future__ import annotations

import json
from urllib.parse import parse_qs

from fastapi import Request

from .errors import GatewayError


class RequestBodyReader:
    """Read bounded JSON and form bodies under one HTTP input contract."""

    def __init__(self, max_request_bytes: int):
        self.max_request_bytes = max_request_bytes

    async def raw_body(self, request: Request) -> bytes:
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > self.max_request_bytes:
                raise GatewayError("request_too_large", "Request exceeds size limit", 413)
        return bytes(data)

    @staticmethod
    def parse_json_body(data: bytes):
        try:
            def reject_constant(_):
                raise ValueError()

            def pairs(values):
                result = {}
                for key, value in values:
                    if key in result:
                        raise ValueError()
                    result[key] = value
                return result

            return json.loads(data, parse_constant=reject_constant, object_pairs_hook=pairs)
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise GatewayError("invalid_json", "Valid JSON with unique keys is required", 400)

    async def raw_json_body(self, request: Request):
        if not request.headers.get("content-type", "").startswith("application/json"):
            raise GatewayError("content_type", "application/json is required", 415)
        data = await self.raw_body(request)
        return data, self.parse_json_body(data)

    async def json_body(self, request: Request):
        _, payload = await self.raw_json_body(request)
        return payload

    async def form_body(self, request: Request) -> dict[str, str]:
        if not request.headers.get("content-type", "").startswith("application/x-www-form-urlencoded"):
            raise GatewayError("content_type", "application/x-www-form-urlencoded is required", 415)
        try:
            parsed = parse_qs(
                (await self.raw_body(request)).decode("utf-8"),
                keep_blank_values=True, strict_parsing=True,
            )
        except (UnicodeDecodeError, ValueError):
            raise GatewayError("invalid_form", "Valid form data is required", 400)
        if any(len(values) != 1 for values in parsed.values()):
            raise GatewayError("invalid_form", "Duplicate form fields are not allowed", 400)
        return {key: values[0] for key, values in parsed.items()}
