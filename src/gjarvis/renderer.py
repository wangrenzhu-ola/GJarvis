from __future__ import annotations

import html
import re

from .models import DemandCard, IssueDraft

_MARKDOWN_INLINE_SPECIAL_RE = re.compile(r"([\\`*_{}\[\]()#+\-.!|>])")
_BACKTICK_RUN_RE = re.compile(r"`+")


def render_issue_draft(card: DemandCard) -> IssueDraft:
    """Render a structured demand card as a GitHub Issue draft."""

    body = "\n".join(
        [
            "## Demand",
            "",
            _fenced_text(card.raw_text),
            "",
            "## Background",
            "",
            _safe_inline(card.background),
            "",
            "## Scope / MVP",
            "",
            _numbered(card.scope),
            "",
            "## Acceptance Criteria",
            "",
            _checklist(card.acceptance_criteria),
            "",
            "## Source",
            "",
            f"- Source: {_safe_inline(card.source)}",
            f"- Priority: {_safe_inline(card.priority)}",
            f"- Requester: {_safe_inline(card.requester or 'unknown')}",
            f"- Labels: {', '.join(_safe_inline(label) for label in card.labels)}",
            "",
            "## Non-goals for MVP",
            "",
            _bullets(card.non_goals),
            "",
            "## GCW Handoff",
            "",
            (
                "After this issue is reviewed and created, run the following command "
                "in the Hermes/GCW entry:"
            ),
            "",
            "```text",
            "/gcw <issue-url>",
            "```",
            "",
            "Replace `<issue-url>` with the final GitHub Issue URL.",
        ]
    )
    return IssueDraft(
        title=_neutralize_mentions(card.title),
        body=body,
        labels=card.labels,
    )


def _numbered(items: list[str]) -> str:
    return (
        "\n".join(f"{idx}. {_safe_inline(item)}" for idx, item in enumerate(items, start=1))
        or "1. 待补充"
    )


def _checklist(items: list[str]) -> str:
    return "\n".join(f"- [ ] {_safe_inline(item)}" for item in items) or "- [ ] 待补充"


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {_safe_inline(item)}" for item in items) or "- 待补充"


def _safe_inline(value: str) -> str:
    """Render user-controlled text safely in Markdown inline/list contexts."""

    neutralized = _neutralize_mentions(str(value))
    escaped_html = html.escape(neutralized, quote=True)
    return _MARKDOWN_INLINE_SPECIAL_RE.sub(r"\\\1", escaped_html)


def _fenced_text(value: str) -> str:
    """Render raw demand text inside a code fence that cannot be broken by its content."""

    neutralized = _neutralize_mentions(str(value))
    longest_backtick_run = max(
        (len(match.group(0)) for match in _BACKTICK_RUN_RE.finditer(neutralized)),
        default=0,
    )
    fence = "`" * max(3, longest_backtick_run + 1)
    return "\n".join([f"{fence}text", neutralized, fence])


def _neutralize_mentions(value: str) -> str:
    return value.replace("@", "@\u200b")
