from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GitHubIssueResult:
    created: bool
    message: str
    command: list[str]
    url: str | None = None


class GitHubIssueError(RuntimeError):
    """Raised when an explicit GitHub Issue creation request cannot be completed."""


def build_issue_create_command(
    *, repo: str, title: str, body_file: str | Path, labels: list[str] | None = None
) -> list[str]:
    _validate_repo(repo)
    body_path = Path(body_file)
    if not body_path.exists():
        raise GitHubIssueError(f"Body file does not exist: {body_path}")
    return _append_labels(
        ["gh", "issue", "create", "--repo", repo, "--title", title, "--body-file", str(body_path)], labels
    )


def build_issue_create_command_with_body(
    *, repo: str, title: str, body: str, labels: list[str] | None = None
) -> list[str]:
    _validate_repo(repo)
    return _append_labels(["gh", "issue", "create", "--repo", repo, "--title", title, "--body", body], labels)


def create_issue(
    *,
    repo: str,
    title: str,
    body_file: str | Path,
    labels: list[str] | None = None,
    dry_run: bool = True,
) -> GitHubIssueResult:
    """Create a GitHub Issue through the GitHub CLI.

    Safe-by-default behavior:
    - caller must provide an explicit `repo`;
    - `dry_run=True` only returns the command that would run;
    - real creation checks that `gh` exists and `gh auth status` succeeds.
    """

    command = build_issue_create_command(repo=repo, title=title, body_file=body_file, labels=labels)
    if dry_run:
        return GitHubIssueResult(False, "Dry run only; no GitHub Issue was created.", command)

    if shutil.which("gh") is None:
        raise GitHubIssueError(
            "GitHub CLI `gh` was not found. Install it or rerun with --dry-run and create the issue manually."
        )

    auth = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True, check=False)
    if auth.returncode != 0:
        details = (auth.stderr or auth.stdout).strip()
        raise GitHubIssueError(
            "GitHub CLI is not authenticated. Run `gh auth login` or rerun with --dry-run."
            + (f" Details: {details}" if details else "")
        )

    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        details = (completed.stderr or completed.stdout).strip()
        raise GitHubIssueError(f"gh issue create failed: {details}")

    url = completed.stdout.strip().splitlines()[-1] if completed.stdout.strip() else None
    return GitHubIssueResult(True, "GitHub Issue created.", command, url=url)


def _append_labels(command: list[str], labels: list[str] | None = None) -> list[str]:
    for label in labels or []:
        if label:
            command.extend(["--label", label])
    return command


def _validate_repo(repo: str) -> None:
    parts = (repo or "").split("/")
    if len(parts) != 2 or not all(parts):
        raise GitHubIssueError("Repo must be explicit and use owner/name format, e.g. wangrenzhu-ola/GJarvis.")
