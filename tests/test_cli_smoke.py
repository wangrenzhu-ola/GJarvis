from pathlib import Path

from gjarvis.cli import main
from gjarvis.github_client import GitHubIssueResult


def test_cli_draft_writes_markdown(tmp_path, capsys):
    output = tmp_path / "issue.md"
    rc = main(
        [
            "draft",
            "帮我做一个需求入口，需要生成 Issue 草稿并输出 GCW handoff",
            "--source",
            "cli",
            "--priority",
            "high",
            "--output",
            str(output),
        ]
    )

    captured = capsys.readouterr()
    assert rc == 0
    assert "Wrote issue draft" in captured.out
    body = output.read_text(encoding="utf-8")
    assert "## Acceptance Criteria" in body
    assert "## GCW Handoff" in body


def test_cli_default_draft_from_direct_text(capsys):
    rc = main(["需要生成结构化 Issue 草稿"])

    captured = capsys.readouterr()
    assert rc == 0
    assert "## Demand" in captured.out
    assert "## Scope / MVP" in captured.out


def test_cli_gcw_handoff(capsys):
    url = "https://github.com/wangrenzhu-ola/GJarvis/issues/1"
    rc = main(["gcw-handoff", url])

    captured = capsys.readouterr()
    assert rc == 0
    assert f"/gcw {url}" in captured.out


def test_cli_draft_from_file(tmp_path, capsys):
    demand_file = tmp_path / "demand.txt"
    demand_file.write_text("需要从文件读取需求并生成 Markdown Issue", encoding="utf-8")

    rc = main(["draft", "--file", str(demand_file)])

    captured = capsys.readouterr()
    assert rc == 0
    assert "## Demand" in captured.out
    assert "从文件读取需求" in captured.out


def test_cli_draft_create_dry_run_does_not_write_tempfile(monkeypatch, capsys):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("dry-run must not write the generated issue body to a tempfile")

    monkeypatch.setattr("gjarvis.cli.tempfile.NamedTemporaryFile", fail_if_called)

    rc = main(["draft", "敏感需求 @ops", "--create", "--repo", "owner/repo"])

    captured = capsys.readouterr()
    assert rc == 0
    assert "Dry run only" in captured.out
    assert "<generated-body-file-created-only-with---yes>" in captured.out


def test_cli_draft_create_yes_cleans_temporary_body_file(monkeypatch, capsys):
    seen: dict[str, Path] = {}

    def fake_create_issue(*, repo, title, body_file, labels, dry_run):
        body_path = Path(body_file)
        seen["body_file"] = body_path
        assert repo == "owner/repo"
        assert not dry_run
        assert body_path.exists()
        assert "敏感需求" in body_path.read_text(encoding="utf-8")
        command = [
            "gh",
            "issue",
            "create",
            "--repo",
            repo,
            "--title",
            title,
            "--body-file",
            str(body_path),
        ]
        return GitHubIssueResult(
            True,
            "GitHub Issue created.",
            command,
            url="https://github.com/owner/repo/issues/1",
        )

    monkeypatch.setattr("gjarvis.cli.create_issue", fake_create_issue)

    rc = main(
        ["draft", "敏感需求 @ops", "--create", "--repo", "owner/repo", "--yes"]
    )

    captured = capsys.readouterr()
    assert rc == 0
    assert "GitHub Issue created." in captured.out
    assert seen["body_file"]
    assert not seen["body_file"].exists()
