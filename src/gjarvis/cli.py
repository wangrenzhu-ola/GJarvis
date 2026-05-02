from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .github_client import GitHubIssueError, GitHubIssueResult, create_issue
from .parser import parse_demand
from .renderer import render_issue_draft


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in {"draft", "create-issue", "gcw-handoff", "-h", "--help"}:
        argv.insert(0, "draft")
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except (ValueError, GitHubIssueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gjarvis",
        description="GJarvis MVP: natural-language demand intake to GitHub Issue draft and GCW handoff.",
    )
    subparsers = parser.add_subparsers(dest="command")

    draft = subparsers.add_parser("draft", help="Generate a structured Markdown Issue draft.")
    _add_draft_arguments(draft)
    draft.set_defaults(func=_cmd_draft)

    create = subparsers.add_parser("create-issue", help="Create a GitHub Issue through gh; defaults to dry-run.")
    create.add_argument("--repo", required=True, help="GitHub repo in owner/name format.")
    create.add_argument("--title", required=True, help="Issue title.")
    create.add_argument("--body-file", required=True, help="Path to issue body markdown.")
    create.add_argument("--label", action="append", default=[], help="Issue label. Repeatable.")
    create.add_argument("--dry-run", action="store_true", default=True, help="Print command without creating (default).")
    create.add_argument("--yes", action="store_true", help="Actually run gh issue create. Requires --repo and gh auth.")
    create.set_defaults(func=_cmd_create_issue)

    handoff = subparsers.add_parser("gcw-handoff", help="Print the GCW command for an Issue URL.")
    handoff.add_argument("issue_url", help="GitHub Issue URL to hand off to GCW.")
    handoff.set_defaults(func=_cmd_gcw_handoff)

    return parser


def _add_draft_arguments(parser: argparse.ArgumentParser, *, positional_required: bool = True) -> None:
    parser.add_argument("text", nargs="?", help="Natural-language demand text. Omit when using --file.")
    parser.add_argument("--file", "-f", type=Path, help="Read demand text from a UTF-8 text file.")
    parser.add_argument("--source", default="cli", help="Demand source, e.g. cli/feishu/weixin/hermes-gateway.")
    parser.add_argument("--priority", choices=["low", "medium", "high"], default="medium", help="Demand priority.")
    parser.add_argument("--requester", help="Requester name or team.")
    parser.add_argument("--acceptance", action="append", default=[], help="Acceptance criterion override. Repeatable.")
    parser.add_argument("--label", action="append", default=[], help="Additional label. Repeatable.")
    parser.add_argument("--output", "-o", type=Path, help="Write Markdown/JSON output to file.")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of Markdown.")
    parser.add_argument(
        "--create",
        action="store_true",
        help="Prepare GitHub Issue creation after drafting. Requires --repo; add --yes to actually run.",
    )
    parser.add_argument("--repo", help="GitHub repo in owner/name format; required with --create.")
    parser.add_argument("--yes", action="store_true", help="Actually run gh issue create when used with --create.")


def _cmd_draft(args: argparse.Namespace) -> int:
    text = _read_demand_text(args.text, args.file)
    card = parse_demand(
        text,
        source=args.source,
        priority=args.priority,
        requester=args.requester,
        acceptance=args.acceptance,
        labels=args.label,
    )
    draft = render_issue_draft(card)

    if args.json:
        output = json.dumps({"card": card.to_dict(), "issue": draft.to_dict()}, ensure_ascii=False, indent=2)
    else:
        output = draft.body

    if args.output:
        args.output.write_text(output + "\n", encoding="utf-8")
        print(f"Wrote issue draft to {args.output}")
    else:
        print(output)

    if args.create:
        if not args.repo:
            raise GitHubIssueError("--create requires explicit --repo owner/name.")
        if args.json:
            raise GitHubIssueError("--create writes a temporary Markdown body; omit --json for issue creation.")
        result = _create_issue_from_draft(
            args.repo,
            draft.title,
            draft.body,
            draft.labels,
            dry_run=not args.yes,
        )
        _print_issue_result(result.created, result.message, result.command, result.url)
    return 0


def _create_issue_from_draft(
    repo: str, title: str, body: str, labels: list[str], *, dry_run: bool
) -> GitHubIssueResult:
    """Create an issue from generated Markdown without leaking dry-run bodies to disk."""

    _validate_repo_arg(repo)
    if dry_run:
        command = [
            "gh",
            "issue",
            "create",
            "--repo",
            repo,
            "--title",
            title,
            "--body-file",
            "<generated-body-file-created-only-with---yes>",
        ]
        for label in labels:
            if label:
                command.extend(["--label", label])
        return GitHubIssueResult(False, "Dry run only; no GitHub Issue was created.", command)

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", suffix=".md", delete=False
        ) as tmp:
            tmp.write(body)
            tmp_path = Path(tmp.name)
        return create_issue(
            repo=repo,
            title=title,
            body_file=tmp_path,
            labels=labels,
            dry_run=False,
        )
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def _validate_repo_arg(repo: str) -> None:
    parts = (repo or "").split("/")
    if len(parts) != 2 or not all(parts):
        raise GitHubIssueError(
            "Repo must be explicit and use owner/name format, e.g. wangrenzhu-ola/GJarvis."
        )


def _cmd_create_issue(args: argparse.Namespace) -> int:
    dry_run = not args.yes
    result = create_issue(
        repo=args.repo,
        title=args.title,
        body_file=args.body_file,
        labels=args.label,
        dry_run=dry_run,
    )
    _print_issue_result(result.created, result.message, result.command, result.url)
    return 0


def _cmd_gcw_handoff(args: argparse.Namespace) -> int:
    print(f"/gcw {args.issue_url}")
    print("Paste this command into the Hermes/GCW entry to start the PMO-led execution workflow.")
    return 0


def _read_demand_text(text: str | None, file_path: Path | None) -> str:
    if file_path:
        if not file_path.exists():
            raise ValueError(f"Demand file does not exist: {file_path}")
        file_text = file_path.read_text(encoding="utf-8")
        if text:
            return f"{text}\n{file_text}"
        return file_text
    if text:
        return text
    raise ValueError("Provide demand text or --file.")


def _print_issue_result(created: bool, message: str, command: list[str], url: str | None) -> None:
    print(message)
    print("Command:")
    print(" ".join(_shell_quote(part) for part in command))
    if created and url:
        print(f"Issue URL: {url}")
        print(f"GCW handoff: /gcw {url}")


def _shell_quote(value: str) -> str:
    if not value:
        return "''"
    if any(ch.isspace() or ch in "'\"$`\\" for ch in value):
        return "'" + value.replace("'", "'\\''") + "'"
    return value


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
