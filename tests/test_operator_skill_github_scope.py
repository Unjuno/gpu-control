from pathlib import Path
import re


def test_operator_skill_honors_all_repository_scope_and_checks_live_flow():
    root = Path(__file__).resolve().parents[1]
    skill = (root / ".cursor/skills/gpu-control-operator/SKILL.md").read_text(
        encoding="utf-8"
    )
    github_flow = skill.split("## Owner-selected GitHub training source", 1)[1].split(
        "\n## ", 1
    )[0]
    github_flow = re.sub(r"\s+", " ", github_flow)

    assert "choose all repositories when they want current and future repositories" in github_flow
    assert "choose specific repositories only when they asked for narrower access" in github_flow
    assert "inspect the returned `machine_state.repository_selection`" in github_flow
    assert "If the returned selection conflicts with the requested scope, do not send that link" in github_flow
