from gjarvis.parser import parse_demand
from gjarvis.renderer import render_issue_draft


def test_render_issue_draft_contains_gcw_and_core_sections():
    card = parse_demand("需要一个需求入口，生成 GitHub Issue 草稿并输出 GCW handoff", priority="high")
    draft = render_issue_draft(card)

    assert draft.title == card.title
    assert "## Demand" in draft.body
    assert "## Background" in draft.body
    assert "## Scope / MVP" in draft.body
    assert "## Acceptance Criteria" in draft.body
    assert "## GCW Handoff" in draft.body
    assert "/gcw <issue-url>" in draft.body
    assert "priority-high" in draft.labels


def test_render_issue_draft_neutralizes_mentions_and_safely_renders_metadata():
    card = parse_demand(
        "请 @ops 处理 `deploy`，并通知 @all\n```danger```",
        source="feishu<script>[x](https://example.com)",
        requester="<b>@alice</b>",
        labels=["@urgent", "team[infra]"],
        acceptance=["通知 @ops 完成"],
    )
    draft = render_issue_draft(card)

    assert "@ops" not in draft.title
    assert "@ops" not in draft.body
    assert "@all" not in draft.body
    assert "@alice" not in draft.body
    assert "@urgent" not in draft.body
    assert "@\u200bops" in draft.body
    assert "@\u200ball" in draft.body
    assert "@\u200balice" in draft.body
    assert "@\u200burgent" in draft.body
    assert "&lt;script&gt;" in draft.body
    assert "\\[x\\]\\(https://example\\.com\\)" in draft.body
    assert "````text" in draft.body
