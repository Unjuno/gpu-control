"""Admit owner-authored GitHub issue comments as bounded check requests."""

import re
import time

from gpu_control.hex import LOWERCASE_HEX_40_PATTERN
from gpu_control.utc_timestamp import UtcTimestampError, parse_utc_timestamp
from project_control.errors import Rejected, require
from project_control.github_api import api
from project_control.input_json import load_json


_HEX40 = re.compile(LOWERCASE_HEX_40_PATTERN)
MAX_COMMENT_AGE_SECONDS = 6 * 60 * 60  # tolerate hosted-runner queueing, still bound stale requests


def parse_request(body, policy):
    require(isinstance(body, str) and len(body.encode()) <= 4096, "invalid_command_size")
    header, sep, payload = body.partition("\n")
    require(header.rstrip("\r") == "/gpu check" and sep, "use_gpu_check_json")
    request = load_json(payload)
    require(isinstance(request, dict) and set(request) == {"repository", "sha", "workload"}, "invalid_fields")
    require(all(isinstance(value, str) for value in request.values()), "invalid_field_type")
    require(_HEX40.fullmatch(request["sha"]), "immutable_sha_required")
    entry = policy["workloads"].get(request["workload"])
    require(entry is not None and request["repository"] == entry["repository"], "unregistered_workload")
    return request


def validate_event(event, env, policy):
    try:
        require(env["GITHUB_EVENT_NAME"] == "issue_comment" and event["action"] == "created", "invalid_event")
        require(env["GITHUB_REPOSITORY"] == policy["repository"], "wrong_repository")
        require(env["GITHUB_REF"] == "refs/heads/main", "main_only")
        require(env["GITHUB_RUN_ATTEMPT"] == "1", "new_comment_required_for_retry")
        require(env["GITHUB_ACTOR_ID"] == str(policy["owner_id"]), "wrong_actor")
        require(_HEX40.fullmatch(env["GITHUB_SHA"]), "invalid_control_sha")
        require(re.fullmatch(r"[1-9][0-9]{0,19}", env["GITHUB_RUN_ID"]), "invalid_run_id")
        repo, comment, issue = event["repository"], event["comment"], event["issue"]
        require(repo["id"] == policy["repository_id"] and repo["owner"]["id"] == policy["owner_id"], "wrong_repository_identity")
        require(event["sender"]["id"] == comment["user"]["id"] == policy["owner_id"], "owner_account_required")
        require(comment["user"]["type"] == "User", "owner_account_required")
        require(type(comment["id"]) is int and comment["id"] > 0, "invalid_comment_id")
        require(issue["number"] == policy["issue_number"] and "pull_request" not in issue and issue["state"] == "open", "wrong_control_issue")
        require(comment["created_at"] == comment["updated_at"], "edited_comment_rejected")
        return parse_request(comment["body"], policy)
    except (KeyError, TypeError, AttributeError):
        raise Rejected("malformed_event") from None


def verify_live_comment(event, policy, get=api, now=None):
    old = event["comment"]
    actual = get(f'/repos/{policy["repository"]}/issues/comments/{old["id"]}')
    issue = get(f'/repos/{policy["repository"]}/issues/{policy["issue_number"]}')
    require(issue.get("state") == "open" and "pull_request" not in issue, "issue_closed_or_changed")
    require(actual.get("id") == old["id"] and actual.get("user", {}).get("id") == policy["owner_id"], "comment_identity_changed")
    require(actual.get("issue_url") == f'https://api.github.com/repos/{policy["repository"]}/issues/{policy["issue_number"]}', "wrong_control_issue")
    require(actual.get("body") == old["body"] and actual.get("updated_at") == actual.get("created_at") == old["created_at"], "comment_changed")
    try:
        created = parse_utc_timestamp(actual["created_at"])
    except UtcTimestampError:
        raise Rejected("invalid_comment_time") from None
    require(-30 <= (time.time() if now is None else now) - created.timestamp() <= MAX_COMMENT_AGE_SECONDS,
            "comment_expired")
