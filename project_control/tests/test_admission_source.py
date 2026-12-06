import base64
import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile

from _test_support import ProjectCheckTestCase, ROOT
from project_control.command import MAX_COMMENT_AGE_SECONDS, parse_request, validate_event, verify_live_comment
from project_control.errors import Rejected
from project_control.input_json import load_json
from project_control.source import fetch_sources


class Tests(ProjectCheckTestCase):
    def get_api(self, *, private=False, owner=241447786, sha=None, symlink=False, corrupt=False, payload=b"x = 1\n"):
        blob = hashlib.sha1(b"blob " + str(len(payload)).encode() + b"\0" + payload).hexdigest()

        def get(path):
            if path == "/repos/Unjuno/orbitune":
                return {"id": 1338946604, "owner": {"id": owner}, "private": private}
            if "/commits/" in path:
                return {"sha": sha or self.request["sha"]}
            if "/contents/" in path:
                data = {
                    "type": "file",
                    "encoding": "base64",
                    "content": base64.b64encode(payload).decode(),
                    "sha": "0" * 40 if corrupt else blob,
                }
                if symlink:
                    data["target"] = "../../secret"
                return data
            raise AssertionError(path)

        return get

    def test_owner_account_admitted(self):
        admitted = validate_event(self.event, self.env, self.policy)
        self.assertTrue(type(admitted).__dataclass_params__.frozen)
        self.assertEqual(admitted.source_request(), self.request)
        self.assertEqual(admitted.control_sha, self.env["GITHUB_SHA"])
        self.assertEqual(admitted.workflow_run_id, self.env["GITHUB_RUN_ID"])
        self.assertEqual(admitted.comment_id, self.event["comment"]["id"])

    def test_admitted_receipt_binding_uses_the_validated_run_context(self):
        admitted = validate_event(self.event, self.env, self.policy)
        self.assertEqual(admitted.receipt_base(), {
            "schema_version": 1,
            "repository": self.request["repository"],
            "source_sha": self.request["sha"],
            "workload": self.request["workload"],
            "control_sha": self.env["GITHUB_SHA"],
            "workflow_run_id": self.env["GITHUB_RUN_ID"],
            "comment_id": self.event["comment"]["id"],
            "gpu_used": False,
            "gpu_authorized": False,
        })

    def test_untrusted_actor_rejected(self):
        for key in ("sender", "comment"):
            event = copy.deepcopy(self.event)
            if key == "sender": event[key]["id"] = 42
            else: event[key]["user"]["id"] = 42
            with self.subTest(key=key), self.assertRaises(Rejected):
                validate_event(event, self.env, self.policy)

    def test_reruns_other_branches_and_wrong_identity_rejected(self):
        for key, value in {"GITHUB_REF": "refs/pull/99/merge", "GITHUB_RUN_ATTEMPT": "2",
                           "GITHUB_ACTOR_ID": "42", "GITHUB_EVENT_NAME": "pull_request_target",
                           "GITHUB_SHA": "main", "GITHUB_RUN_ID": "1;echo wrong"}.items():
            with self.subTest(key=key), self.assertRaises(Rejected):
                validate_event(self.event, dict(self.env, **{key: value}), self.policy)

    def test_pr_comments_closed_issues_and_edits_rejected(self):
        changes = [("issue", "pull_request", {}), ("issue", "state", "closed"),
                   ("issue", "number", 49), ("comment", "updated_at", "2026-09-21T00:00:01Z")]
        for obj, key, value in changes:
            event = copy.deepcopy(self.event); event[obj][key] = value
            with self.subTest(key=key), self.assertRaises(Rejected):
                validate_event(event, self.env, self.policy)

    def test_input_schema(self):
        bad = ["/gpu check\n[]", "/gpu check\n{}", "/gpu check\n{\"sha\":\"a\",\"sha\":\"b\"}",
               "/gpu run\n{}", "/gpu check\n{\"x\":NaN}", "/gpu check\n" + "x" * 4100]
        for body in bad:
            with self.subTest(body=body[:40]), self.assertRaises(Rejected):
                parse_request(body, self.policy)
        for values in ({"sha": "main"}, {"sha": "a" * 39}, {"sha": True},
                       {"repository": "someone/repo"}, {"command": "rm -rf /"}, {"workload": "unknown"}):
            with self.subTest(values=values), self.assertRaises(Rejected):
                parse_request("/gpu check\n" + json.dumps(dict(self.request, **values)), self.policy)

    def test_shared_json_decoder_preserves_runner_rejection_codes(self):
        cases = (
            ('{"field":1,"field":2}', "duplicate_json_key"),
            ('{"field":NaN}', "nonfinite_json"),
            ('{"field":1e999}', "nonfinite_json"),
            (b"\xff", "invalid_json"),
            ("not-json", "invalid_json"),
        )
        for raw, expected in cases:
            with self.subTest(raw=raw), self.assertRaisesRegex(Rejected, expected):
                load_json(raw)

    def test_source_download_validated(self):
        with tempfile.TemporaryDirectory() as directory:
            blobs = fetch_sources(self.request, self.policy, directory, self.get_api())
            self.assertIn("orbitune/tokenizer/vocab.py", blobs)
            self.assertTrue((Path(directory) / ".execution.json").exists())
            self.assertEqual((Path(directory) / "orbitune/tokenizer/vocab.py").read_bytes(), b"x = 1\n")

    def test_wrong_source_identity_and_private_files_rejected(self):
        for kwargs in ({"private": True}, {"owner": 42}, {"sha": "c" * 40}, {"corrupt": True}, {"symlink": True}, {"payload": b"x" * 131073}):
            with self.subTest(kwargs=str(kwargs)[:50]), tempfile.TemporaryDirectory() as directory, self.assertRaises(Rejected):
                fetch_sources(self.request, self.policy, directory, self.get_api(**kwargs))

    def test_no_source_overwrite_or_path_traversal(self):
        policy = copy.deepcopy(self.policy)
        policy["workloads"]["orbitune-tokenizer"]["files"] = ["../../elsewhere.py"]
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(Rejected):
            fetch_sources(self.request, policy, directory, self.get_api())
        with tempfile.TemporaryDirectory() as directory:
            fetch_sources(self.request, self.policy, directory, self.get_api())
            with self.assertRaises(Rejected):
                fetch_sources(self.request, self.policy, directory, self.get_api())

    def test_new_script_project_needs_registry_only(self):
        policy = copy.deepcopy(self.policy)
        policy["workloads"]["orbitune-tokenizer"].update(profile="python-script-v1", entrypoint="smoke.py", files=["smoke.py"], args=[])
        with tempfile.TemporaryDirectory() as directory:
            blobs = fetch_sources(self.request, policy, directory, self.get_api(payload=b"print('ok')\n"))
            self.assertEqual(list(blobs), ["smoke.py"])
        policy["workloads"]["orbitune-tokenizer"]["entrypoint"] = "outside.py"
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(Rejected):
            fetch_sources(self.request, policy, directory, self.get_api())

    def test_live_comment_binding(self):
        actual = copy.deepcopy(self.event["comment"])
        actual["issue_url"] = "https://api.github.com/repos/Unjuno/gpu-control/issues/48"
        def get(path): return self.event["issue"] if path.endswith("/issues/48") else actual
        now = datetime.fromisoformat("2026-09-21T00:00:02+00:00").timestamp()
        verify_live_comment(self.event, self.policy, get, now)
        actual["body"] += "changed"
        with self.assertRaises(Rejected): verify_live_comment(self.event, self.policy, get, now)

    def test_live_comment_timestamp_uses_utc_contract(self):
        for timestamp in (
            "not-a-timestamp",
            "2026-09-21T00:00:00",
            "2026-09-21T01:00:00+01:00",
        ):
            event = copy.deepcopy(self.event)
            event["comment"]["created_at"] = timestamp
            event["comment"]["updated_at"] = timestamp
            actual = copy.deepcopy(event["comment"])
            actual["issue_url"] = "https://api.github.com/repos/Unjuno/gpu-control/issues/48"

            def get(path):
                return event["issue"] if path.endswith("/issues/48") else actual

            now = datetime.fromisoformat("2026-09-21T00:00:02+00:00").timestamp()
            with self.subTest(timestamp=timestamp), self.assertRaisesRegex(Rejected, "invalid_comment_time"):
                verify_live_comment(event, self.policy, get, now)

    def test_runner_queue_delay_is_tolerated_but_stale_comment_is_rejected(self):
        actual = copy.deepcopy(self.event["comment"])
        actual["issue_url"] = "https://api.github.com/repos/Unjuno/gpu-control/issues/48"
        def get(path): return self.event["issue"] if path.endswith("/issues/48") else actual
        created = datetime.fromisoformat("2026-09-21T00:00:00+00:00").timestamp()
        verify_live_comment(self.event, self.policy, get, created + 2 * 60 * 60)
        with self.assertRaises(Rejected):
            verify_live_comment(self.event, self.policy, get, created + MAX_COMMENT_AGE_SECONDS + 1)

