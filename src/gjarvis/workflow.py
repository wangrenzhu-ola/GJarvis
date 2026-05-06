from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from .github_client import GitHubIssueResult, build_issue_create_command_with_body, create_issue
from .parser import parse_demand
from .renderer import render_issue_draft


def build_conversation_response(payload: dict[str, Any]) -> dict[str, Any]:
    """Run the demand-intake workflow for an HTTP/adapter conversation payload.

    Safe defaults:
    - GitHub issue creation is dry-run unless `yes` is explicitly true;
    - repo must be explicit before any GitHub command is prepared;
    - GCW handoff is a command hint unless an issue URL is supplied/created.
    """

    text = _require_text(payload)
    card = parse_demand(
        text,
        source=str(payload.get("source") or "http"),
        priority=str(payload.get("priority") or "medium"),
        requester=_optional_str(payload.get("requester")),
        acceptance=_list_of_str(payload.get("acceptance")),
        labels=_list_of_str(payload.get("labels")),
    )
    draft = render_issue_draft(card)

    repo = _optional_str(payload.get("repo"))
    yes = _explicit_yes(payload.get("yes"))
    dry_run = not yes
    github = None
    if repo:
        github_result = _prepare_or_create_issue(repo, draft.title, draft.body, draft.labels, dry_run=dry_run)
        github = _github_result_to_dict(github_result)

    issue_url = _optional_str(payload.get("issue_url"))
    if github and github.get("created") and github.get("url"):
        issue_url = str(github["url"])

    return {
        "ok": True,
        "card": card.to_dict(),
        "issue": draft.to_dict(),
        "github": github,
        "gcw": build_gcw_handoff(issue_url),
        "safety": {
            "github_write_performed": bool(github and github.get("created")),
            "dry_run_default": True,
            "real_github_write_requires_yes": True,
        },
    }


def build_gcw_handoff(issue_url: str | None = None) -> dict[str, Any]:
    command = f"/gcw {issue_url}" if issue_url else "/gcw <issue-url>"
    return {
        "ready": bool(issue_url),
        "command": command,
        "instructions": "Paste this command into the Hermes/GCW entry after the GitHub Issue is reviewed/created.",
    }


def _prepare_or_create_issue(
    repo: str, title: str, body: str, labels: list[str], *, dry_run: bool
) -> GitHubIssueResult:
    if dry_run:
        command = build_issue_create_command_with_body(repo=repo, title=title, body=body, labels=labels)
        return GitHubIssueResult(False, "Dry run only; no GitHub Issue was created.", command)

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".md", delete=False) as tmp:
            tmp.write(body)
            tmp_path = Path(tmp.name)
        return create_issue(repo=repo, title=title, body_file=tmp_path, labels=labels, dry_run=dry_run)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def _github_result_to_dict(result: GitHubIssueResult) -> dict[str, Any]:
    return {
        "created": result.created,
        "message": result.message,
        "command": result.command,
        "url": result.url,
    }


def _require_text(payload: dict[str, Any]) -> str:
    text = payload.get("text") or payload.get("message") or payload.get("demand")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("conversation payload requires non-empty `text` string")
    return text


def _explicit_yes(value: Any) -> bool:
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in {"yes", "true", "1", "y"}
    return False


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _list_of_str(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str):
        return [value]
    return [str(value)]
