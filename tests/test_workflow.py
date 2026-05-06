from gjarvis.workflow import _explicit_yes, build_conversation_response, build_gcw_handoff


def test_conversation_response_dry_run_issue_and_gcw_hint():
    result = build_conversation_response(
        {
            "text": "需要一个 HTTP 对话入口，生成 Issue 草稿并输出 GCW handoff",
            "source": "test",
            "priority": "high",
            "requester": "pytest",
            "repo": "wangrenzhu-ola/GJarvis",
        }
    )

    assert result["ok"] is True
    assert result["card"]["source"] == "test"
    assert result["issue"]["title"]
    assert result["github"]["created"] is False
    assert result["github"]["command"][:4] == ["gh", "issue", "create", "--repo"]
    assert "--body" in result["github"]["command"]
    assert "--body-file" not in result["github"]["command"]
    assert result["gcw"]["command"] == "/gcw <issue-url>"
    assert result["safety"]["github_write_performed"] is False


def test_github_write_confirmation_requires_explicit_yes():
    assert _explicit_yes(True) is True
    assert _explicit_yes("yes") is True
    assert _explicit_yes("true") is True
    assert _explicit_yes("1") is True
    assert _explicit_yes(False) is False
    assert _explicit_yes("false") is False
    assert _explicit_yes("no") is False
    assert _explicit_yes("0") is False
    assert _explicit_yes(1) is False


def test_gcw_handoff_with_issue_url_ready():
    handoff = build_gcw_handoff("https://github.com/wangrenzhu-ola/GJarvis/issues/3")

    assert handoff["ready"] is True
    assert handoff["command"] == "/gcw https://github.com/wangrenzhu-ola/GJarvis/issues/3"
