"""Compose the Project Checks execution lifecycle and persist its bounded report."""

from pathlib import Path
import json

from project_control.command import verify_live_comment
from project_control.errors import Rejected
from project_control.execution import execute
from project_control.source import fetch_sources


def execute_check(event, request, policy, base, run_id, runner_temp, report_path, *,
                  verify=verify_live_comment, stage=fetch_sources, run=execute):
    try:
        verify(event, policy)
        source = Path(runner_temp) / ("project-source-" + run_id)
        source.mkdir(mode=0o755)
        blobs = stage(request, policy, source)
        metrics = run(source, "project-check-" + run_id, policy["workloads"][request["workload"]])
        report = dict(base, state="passed", source_blobs=blobs, metrics=metrics)
    except Exception as exc:
        # Do not expose source/provider exceptions, logs, secrets, or free-form text.
        code = str(exc) if isinstance(exc, Rejected) else "check_infrastructure_error"
        report = dict(base, state="failed", code=code)
    Path(report_path).write_text(json.dumps(report, sort_keys=True, allow_nan=False) + "\n")
    if report["state"] != "passed":
        raise SystemExit(1)
