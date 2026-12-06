"""Fixed-origin, bounded GitHub API transport for Project Checks."""

import json
from urllib.request import Request, build_opener, HTTPRedirectHandler

from project_control.errors import require
from project_control.input_json import load_json


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api(path, *, token=None, payload=None):
    require(path.startswith("/repos/"), "fixed_github_api_only")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "gpu-control-project-check"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None if payload is None else json.dumps(payload, allow_nan=False).encode()
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = Request("https://api.github.com" + path, data=data, headers=headers)
    with build_opener(NoRedirect).open(req, timeout=20) as response:
        raw = response.read(1048577)
    require(len(raw) <= 1048576, "response_too_large")
    return load_json(raw)
