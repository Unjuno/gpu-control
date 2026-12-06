import json
from pathlib import Path
import tempfile

from _test_support import ProjectCheckTestCase, ROOT
from project_control.errors import Rejected
from project_control.publisher import publish_result
from project_control.receipt import public_receipt


class Tests(ProjectCheckTestCase):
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

