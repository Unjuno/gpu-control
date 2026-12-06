"""Owner-account Issue -> bounded external-source CPU check -> sanitized receipt.

No shell interpolation, target builds, provider keys, database or OAuth are needed.
Only registry-selected source files are downloaded; source code never runs on host.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = ROOT.parent
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))
SOURCE_ROOT = REPOSITORY_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))
from project_control.errors import Rejected, require
from project_control.command import validate_event, verify_live_comment
from project_control.execution import execute
from project_control.input_json import load_json
from project_control.publisher import publish_result
from project_control.source import fetch_sources
def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["validate", "execute", "publish"])
    p.add_argument("--report", required=True)
    args = p.parse_args()
    policy = load_json((ROOT / "policy.json").read_bytes())
    raw_event = Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()
    require(len(raw_event) <= 262144, "event_too_large")
    event = load_json(raw_event)
    request = validate_event(event, os.environ, policy)
    report_path = Path(args.report)
    run_id = os.environ["GITHUB_RUN_ID"]
    base = {"schema_version": 1, "repository": request["repository"], "source_sha": request["sha"],
            "workload": request["workload"], "control_sha": os.environ["GITHUB_SHA"], "workflow_run_id": run_id,
            "comment_id": event["comment"]["id"], "gpu_used": False, "gpu_authorized": False}
    if args.mode == "validate":
        verify_live_comment(event, policy)
        return
    if args.mode == "execute":
        try:
            verify_live_comment(event, policy)
            source = Path(os.environ["RUNNER_TEMP"]) / ("project-source-" + run_id)
            source.mkdir(mode=0o755)
            blobs = fetch_sources(request, policy, source)
            report = dict(base, state="passed", source_blobs=blobs, metrics=execute(source, "project-check-" + run_id, policy["workloads"][request["workload"]]))
        except Exception as exc:
            # No source/provider exceptions, logs, secrets or free-form text in public output.
            report = dict(base, state="failed", code=str(exc) if isinstance(exc, Rejected) else "check_infrastructure_error")
        report_path.write_text(json.dumps(report, sort_keys=True, allow_nan=False) + "\n")
        if report["state"] != "passed":
            raise SystemExit(1)
        return
    # This mode runs on a DIFFERENT runner from target code, with issues:write only here.
    publish_result(report_path, base, policy, run_id, os.environ.get("GITHUB_TOKEN"))


if __name__ == "__main__":
    try:
        main()
    except Rejected as exc:
        raise SystemExit(str(exc)) from None
