from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

Priority = Literal["low", "medium", "high"]


@dataclass
class DemandCard:
    """Structured demand card produced from natural-language intake."""

    title: str
    background: str
    scope: list[str]
    acceptance_criteria: list[str]
    non_goals: list[str]
    priority: Priority = "medium"
    labels: list[str] = field(default_factory=list)
    source: str = "cli"
    raw_text: str = ""
    requester: str | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class IssueDraft:
    """Markdown-ready GitHub Issue draft."""

    title: str
    body: str
    labels: list[str]
    gcw_command_hint: str = "/gcw <issue-url>"

    def to_dict(self) -> dict[str, object]:
        return asdict(self)
