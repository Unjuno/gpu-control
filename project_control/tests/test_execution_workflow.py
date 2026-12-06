import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from _test_support import ProjectCheckTestCase, ROOT
from project_control.errors import Rejected
from project_control.execution import bounded_process, clean_environment, container_args
from project_control.workflow import execute_check


class Tests(ProjectCheckTestCase):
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

