"""Publish only a bounded, sanitized Project Checks receipt."""

import json
from pathlib import Path

from project_control.errors import require
from project_control.github_api import api
from project_control.input_json import load_json
from project_control.receipt import public_receipt


def publish_result(report_path, base, policy, run_id, token, *, post=api):
    report_path = Path(report_path)
    if report_path.exists():
        raw = report_path.read_bytes()
        require(len(raw) <= 16384, "report_too_large")
        report = public_receipt(load_json(raw), base, policy)
    else:
        report = public_receipt(
            dict(base, state="failed", code="check_runner_failed_or_cancelled"),
            base,
            policy,
        )

    # Reconstruct public text only from the strict receipt schema. Raw output,
    # arbitrary artifact fields, and Markdown control characters are excluded.
    text = json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2)
    text = text.replace("`", "\\u0060").replace("@", "\\u0040").replace("<", "\\u003c")
    require(len(text) <= 20000, "report_too_large")
    url = f'https://github.com/{policy["repository"]}/actions/runs/{run_id}'
    body = (
        f"### Project CPU check\n\n[Actions run]({url})\n\n```json\n{text}\n```\n\n"
        "CPU evidence only; no GPU was requested or authorized."
    )
    require(bool(token), "comment_token_required")
    post(
        f'/repos/{policy["repository"]}/issues/{policy["issue_number"]}/comments',
        token=token,
        payload={"body": body},
    )
