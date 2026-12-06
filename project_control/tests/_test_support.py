"""Shared fixtures for Project Checks test suites."""

import base64
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))


class ProjectCheckTestCase(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads((ROOT / "policy.json").read_text())
        self.request = {"repository": "Unjuno/orbitune", "sha": "a" * 40, "workload": "orbitune-tokenizer"}
        self.env = {"GITHUB_EVENT_NAME": "issue_comment", "GITHUB_REPOSITORY": "Unjuno/gpu-control",
                    "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_ACTOR_ID": "241447786",
                    "GITHUB_SHA": "b" * 40, "GITHUB_RUN_ID": "1234"}
        self.event = {"action": "created", "repository": {"id": 1342703665, "owner": {"id": 241447786}},
                      "sender": {"id": 241447786}, "issue": {"number": 48, "state": "open"},
                      "comment": {"id": 25, "user": {"id": 241447786, "type": "User"},
                                  "created_at": "2026-09-21T00:00:00Z", "updated_at": "2026-09-21T00:00:00Z",
                                  "body": "/gpu check\n" + json.dumps(self.request)}}

    def get_api(self, *, private=False, owner=241447786, sha=None, symlink=False, corrupt=False, payload=b"x = 1\n"):
        blob = hashlib.sha1(b"blob " + str(len(payload)).encode() + b"\0" + payload).hexdigest()
        def get(path):
            if path == "/repos/Unjuno/orbitune":
                return {"id": 1338946604, "owner": {"id": owner}, "private": private}
            if "/commits/" in path: return {"sha": sha or self.request["sha"]}
            if "/contents/" in path:
                data = {"type": "file", "encoding": "base64", "content": base64.b64encode(payload).decode(),
                        "sha": "0" * 40 if corrupt else blob}
                if symlink: data["target"] = "../../secret"
                return data
            raise AssertionError(path)
        return get
