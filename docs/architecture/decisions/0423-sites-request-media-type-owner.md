# ADR 0423: Give Sites request media-type matching one owner

The Worker entrypoint and MCP OAuth routes each implemented the same
Content-Type rule: compare the media type before parameters, ignoring case and
surrounding whitespace. These callers are part of one HTTP request boundary,
so maintaining two copies adds drift without preserving a meaningful policy
difference.

`worker/http_request_body.js` now owns `requestHasMediaType`; the entrypoint
and OAuth routes consume it. Request-body byte limits, decoders, caller-owned
error/status behavior, and accepted media-type semantics are unchanged. The
Worker architecture guard requires these callers to use the shared helper and
rejects a local duplicate.
