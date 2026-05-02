from pathlib import Path

import pytest

from gjarvis.github_client import GitHubIssueError, build_issue_create_command, create_issue


def test_build_issue_create_command_includes_labels(tmp_path):
    body_file = tmp_path / "issue.md"
    body_file.write_text("body", encoding="utf-8")

    command = build_issue_create_command(
        repo="wangrenzhu-ola/GJarvis",
        title="Smoke issue",
        body_file=body_file,
        labels=["demand", "gcw"],
    )

    assert command[:5] == ["gh", "issue", "create", "--repo", "wangrenzhu-ola/GJarvis"]
    assert "--body-file" in command
    assert "--label" in command
    assert "demand" in command
    assert "gcw" in command


def test_create_issue_dry_run_does_not_require_gh(tmp_path):
    body_file = tmp_path / "issue.md"
    body_file.write_text("body", encoding="utf-8")

    result = create_issue(
        repo="wangrenzhu-ola/GJarvis",
        title="Smoke issue",
        body_file=body_file,
        labels=["demand"],
        dry_run=True,
    )

    assert not result.created
    assert result.command[0:3] == ["gh", "issue", "create"]


def test_create_issue_rejects_missing_repo(tmp_path):
    body_file = tmp_path / "issue.md"
    body_file.write_text("body", encoding="utf-8")

    with pytest.raises(GitHubIssueError):
        create_issue(repo="GJarvis", title="Bad repo", body_file=Path(body_file), dry_run=True)
