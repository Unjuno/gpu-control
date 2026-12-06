import base64
import copy
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
from project_control import runner as r
from project_control.command import (
    MAX_COMMENT_AGE_SECONDS,
    parse_request,
    validate_event,
    verify_live_comment,
)
from project_control.errors import Rejected
from project_control.execution import bounded_process, clean_environment, container_args
from project_control.github_api import NoRedirect, api
from project_control.input_json import load_json
from project_control.publisher import publish_result
from project_control.receipt import public_receipt
from project_control.source import fetch_sources
from project_control.workflow import execute_check


class Tests(unittest.TestCase):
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

    def test_workflow_persists_success_and_bounded_failure(self):
        base = {"schema_version": 1, "repository": self.request["repository"],
                "source_sha": self.request["sha"], "workload": self.request["workload"]}
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "report.json"
            observed = []

            def verify(event, policy):
                observed.append("verify")

            def stage(request, policy, source):
                observed.append("stage")
                return {"source.py": "blob-sha"}

            def run(source, name, workload):
                observed.append("run")
                return {"steps": 1}

            execute_check(self.event, self.request, self.policy, base, "1234", directory,
                          report_path, verify=verify, stage=stage, run=run)
            self.assertEqual(observed, ["verify", "stage", "run"])
            self.assertEqual(json.loads(report_path.read_text()), dict(
                base, state="passed", source_blobs={"source.py": "blob-sha"}, metrics={"steps": 1}))

            def reject(event, policy):
                raise Rejected("comment_expired")

            with self.assertRaises(SystemExit) as raised:
                execute_check(self.event, self.request, self.policy, base, "1234", directory,
                              report_path, verify=reject, stage=stage, run=run)
            self.assertEqual(raised.exception.code, 1)
            self.assertEqual(json.loads(report_path.read_text()), dict(
                base, state="failed", code="comment_expired"))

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

    def test_docker_contract(self):
        args = container_args("sha256:" + "a" * 64, "check-123")
        from gpu_control.container_runtime import container_hardening_args
        self.assertEqual(
            args[4:4 + len(container_hardening_args())],
            container_hardening_args(),
        )
        for item in ("none", "--read-only", "ALL", "no-new-privileges", "10001:10001", "--pids-limit", "--memory", "--cpus"):
            self.assertIn(item, args)
        self.assertFalse(any("docker.sock" in a for a in args))
        self.assertNotIn("--privileged", args)
        self.assertNotIn("--gpus", args)
        self.assertNotIn("--env-file", args)
        self.assertNotIn("--mount", args)
        self.assertNotIn("--volume", args)
        with self.assertRaises(Rejected): container_args("image:latest", "check-123")
        with self.assertRaises(Rejected): container_args("sha256:" + "A" * 64, "check-123")

    def test_no_credential_forwarding(self):
        with patch.dict(os.environ, {"GITHUB_TOKEN": "sentinel", "RUNPOD_API_KEY": "sentinel", "MODAL_TOKEN_SECRET": "sentinel"}):
            self.assertFalse(any("TOKEN" in key or "KEY" in key for key in clean_environment()))

    def test_bounded_process_success(self):
        code, raw = bounded_process([sys.executable, "-c", "print('fine')"])
        self.assertEqual((code, raw), (0, b"fine\n"))

    def test_bounded_process_overflow(self):
        with self.assertRaises(Rejected):
            bounded_process([sys.executable, "-c", "print('x' * 10000)"], limit=100)

    def test_bounded_process_timeout(self):
        with self.assertRaises(Rejected):
            bounded_process([sys.executable, "-c", "import time;time.sleep(5)"], seconds=0.1)

    def test_public_receipt_revalidates_every_nested_field(self):
        base = {"schema_version": 1, "repository": self.request["repository"], "source_sha": self.request["sha"],
                "workload": self.request["workload"], "control_sha": self.env["GITHUB_SHA"],
                "workflow_run_id": self.env["GITHUB_RUN_ID"], "comment_id": 25,
                "gpu_used": False, "gpu_authorized": False}
        source_path = self.policy["workloads"][self.request["workload"]]["files"][0]
        good = dict(base, state="passed", source_blobs={source_path: "c" * 40},
                    metrics={"values": {"checks": 6, "loss": 1.25},
                             "image_id": "sha256:" + "d" * 64, "elapsed_seconds": 1.5})
        self.assertEqual(public_receipt(good, base, self.policy), good)

        forged = [
            dict(good, stdout="attacker controlled"),
            dict(good, source_blobs={source_path: "not-a-blob"}),
            dict(good, source_blobs={"other.py": "c" * 40}),
            dict(good, metrics=dict(good["metrics"], injected="value")),
            dict(good, metrics={"values": {"secret": "text"}, "image_id": "sha256:" + "d" * 64, "elapsed_seconds": 1.5}),
            dict(good, metrics={"values": {"loss": float("nan")}, "image_id": "sha256:" + "d" * 64, "elapsed_seconds": 1.5}),
            dict(good, metrics={"values": {"loss": 1.0}, "image_id": "latest", "elapsed_seconds": 1.5}),
            dict(good, metrics={"values": {"loss": 1.0}, "image_id": "sha256:" + "d" * 64, "elapsed_seconds": 999}),
        ]
        for report in forged:
            with self.subTest(report=str(report)[:100]), self.assertRaises(Rejected):
                public_receipt(report, base, self.policy)

        failed = dict(base, state="failed", code="project_check_failed")
        self.assertEqual(public_receipt(failed, base, self.policy), failed)
        with self.assertRaises(Rejected):
            public_receipt(dict(failed, stderr="forged"), base, self.policy)

    def test_receipt_sanitizer_has_one_owner_and_runner_delegates(self):
        import ast

        runner_path = ROOT / "runner.py"
        receipt_path = ROOT / "receipt.py"
        publisher_path = ROOT / "publisher.py"
        runner_tree = ast.parse(runner_path.read_text(encoding="utf-8"))
        receipt_tree = ast.parse(receipt_path.read_text(encoding="utf-8"))
        publisher_tree = ast.parse(publisher_path.read_text(encoding="utf-8"))
        receipt_owners = [node for node in receipt_tree.body
                          if isinstance(node, ast.FunctionDef) and node.name == "public_receipt"]
        self.assertEqual(len(receipt_owners), 1)
        self.assertFalse(any(isinstance(node, ast.FunctionDef) and node.name == "public_receipt"
                             for node in runner_tree.body))
        self.assertTrue(any(isinstance(node, ast.ImportFrom)
                            and node.module == "project_control.receipt"
                            and any(alias.name == "public_receipt" for alias in node.names)
                            for node in publisher_tree.body))
        main = next(node for node in runner_tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "main")
        runner_environment_reads = {
            node.slice.value for node in ast.walk(main)
            if isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Attribute)
            and isinstance(node.value.value, ast.Name)
            and node.value.value.id == "os"
            and node.value.attr == "environ"
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
        }
        self.assertFalse(runner_environment_reads & {"GITHUB_SHA", "GITHUB_RUN_ID"})
        runner_environment_literals = {
            node.value for node in ast.walk(main)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        self.assertFalse(runner_environment_literals & {"GITHUB_SHA", "GITHUB_RUN_ID"})
        self.assertTrue(any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "receipt_base"
            for node in ast.walk(main)
        ))
        self.assertTrue(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                            and node.func.id == "publish_result" for node in ast.walk(main)))
        self.assertTrue(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                            and node.func.id == "public_receipt" for node in ast.walk(publisher_tree)))

    def test_github_transport_and_json_decoder_have_single_owners(self):
        import ast

        runner_tree = ast.parse((ROOT / "runner.py").read_text(encoding="utf-8"))
        command_tree = ast.parse((ROOT / "command.py").read_text(encoding="utf-8"))
        execution_tree = ast.parse((ROOT / "execution.py").read_text(encoding="utf-8"))
        publisher_tree = ast.parse((ROOT / "publisher.py").read_text(encoding="utf-8"))
        workflow_tree = ast.parse((ROOT / "workflow.py").read_text(encoding="utf-8"))
        api_tree = ast.parse((ROOT / "github_api.py").read_text(encoding="utf-8"))
        json_tree = ast.parse((ROOT / "input_json.py").read_text(encoding="utf-8"))
        source_tree = ast.parse((ROOT / "source.py").read_text(encoding="utf-8"))
        api_owners = [node for node in api_tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "api"]
        redirect_owners = [node for node in api_tree.body
                           if isinstance(node, ast.ClassDef) and node.name == "NoRedirect"]
        json_owners = [node for node in json_tree.body
                       if isinstance(node, ast.FunctionDef) and node.name == "load_json"]
        source_owners = [node for node in source_tree.body
                         if isinstance(node, ast.FunctionDef) and node.name == "fetch_sources"]
        command_owners = {
            node.name for node in command_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        command_types = {
            node.name for node in command_tree.body
            if isinstance(node, ast.ClassDef)
        }
        execution_owners = {
            node.name for node in execution_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        publisher_owners = {
            node.name for node in publisher_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        workflow_owners = {
            node.name for node in workflow_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        self.assertEqual(len(api_owners), 1)
        self.assertEqual(len(redirect_owners), 1)
        self.assertEqual(len(json_owners), 1)
        self.assertEqual(len(source_owners), 1)
        self.assertFalse(any(isinstance(node, (ast.FunctionDef, ast.ClassDef))
                             and node.name in {"api", "NoRedirect", "load_json", "fetch_sources",
                                               "parse_request", "validate_event", "verify_live_comment",
                                               "clean_environment", "container_args", "bounded_process", "execute",
                                               "publish_result", "execute_check"}
                             for node in runner_tree.body))
        imported_owners = {
            node.module: {alias.name for alias in node.names}
            for node in runner_tree.body if isinstance(node, ast.ImportFrom)
        }
        self.assertIn("load_json", imported_owners.get("project_control.input_json", set()))
        self.assertIn("execute_check", imported_owners.get("project_control.workflow", set()))
        self.assertIn("validate_event", imported_owners.get("project_control.command", set()))
        self.assertIn("verify_live_comment", imported_owners.get("project_control.command", set()))
        self.assertIn("AdmittedCheck", command_types)
        admitted_check = next(node for node in command_tree.body
                              if isinstance(node, ast.ClassDef) and node.name == "AdmittedCheck")
        self.assertTrue({"source_request", "receipt_base"} <= {
            node.name for node in admitted_check.body if isinstance(node, ast.FunctionDef)
        })
        self.assertTrue({"parse_request", "validate_event", "verify_live_comment"} <= command_owners)
        self.assertEqual(workflow_owners, {"execute_check"})
        self.assertIn("execute", {alias.name for node in workflow_tree.body
                                   if isinstance(node, ast.ImportFrom)
                                   and node.module == "project_control.execution" for alias in node.names})
        self.assertIn("fetch_sources", {alias.name for node in workflow_tree.body
                                         if isinstance(node, ast.ImportFrom)
                                         and node.module == "project_control.source" for alias in node.names})
        self.assertIn("verify_live_comment", {alias.name for node in workflow_tree.body
                                               if isinstance(node, ast.ImportFrom)
                                               and node.module == "project_control.command" for alias in node.names})
        self.assertTrue({"clean_environment", "container_args", "bounded_process", "execute"}
                        <= execution_owners)
        publisher_imports = {
            node.module: {alias.name for alias in node.names}
            for node in publisher_tree.body if isinstance(node, ast.ImportFrom)
        }
        self.assertEqual(publisher_owners, {"publish_result"})
        self.assertIn("api", publisher_imports.get("project_control.github_api", set()))
        self.assertIn("public_receipt", publisher_imports.get("project_control.receipt", set()))
        self.assertIn("publish_result", imported_owners.get("project_control.publisher", set()))

    def test_publisher_reconstructs_only_sanitized_receipts(self):
        base = {"schema_version": 1, "repository": self.request["repository"],
                "source_sha": self.request["sha"], "workload": self.request["workload"],
                "control_sha": self.env["GITHUB_SHA"], "workflow_run_id": self.env["GITHUB_RUN_ID"],
                "comment_id": 25, "gpu_used": False, "gpu_authorized": False}
        posted = []

        def post(path, *, token, payload):
            posted.append((path, token, payload))

        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "report.json"
            report_path.write_text(json.dumps(dict(base, state="failed", code="project_check_failed")))
            publish_result(report_path, base, self.policy, "1234", "test-token", post=post)
        self.assertEqual(len(posted), 1)
        path, token, payload = posted[0]
        self.assertEqual(path, "/repos/Unjuno/gpu-control/issues/48/comments")
        self.assertEqual(token, "test-token")
        self.assertIn('"state": "failed"', payload["body"])
        self.assertIn("CPU evidence only", payload["body"])
        self.assertNotIn("stdout", payload["body"])

    def test_publisher_handles_missing_report_and_requires_token(self):
        base = {"schema_version": 1, "repository": self.request["repository"],
                "source_sha": self.request["sha"], "workload": self.request["workload"],
                "control_sha": self.env["GITHUB_SHA"], "workflow_run_id": self.env["GITHUB_RUN_ID"],
                "comment_id": 25, "gpu_used": False, "gpu_authorized": False}
        posted = []

        def post(path, **kwargs):
            posted.append((path, kwargs))

        with tempfile.TemporaryDirectory() as directory:
            publish_result(Path(directory) / "missing.json", base, self.policy, "1234", "token", post=post)
            self.assertIn("check_runner_failed_or_cancelled", posted[0][1]["payload"]["body"])
            with self.assertRaisesRegex(Rejected, "comment_token_required"):
                publish_result(Path(directory) / "missing.json", base, self.policy, "1234", None, post=post)
        self.assertEqual(len(posted), 1)

    def test_fixed_api_no_untrusted_hosts(self):
        with self.assertRaises(Rejected): api("https://evil.example/")
        self.assertIsNone(NoRedirect().redirect_request(None, None, None, None, None, "https://example.org"))


if __name__ == "__main__":
    unittest.main()
