from gjarvis.feishu import handle_feishu_event


def test_feishu_url_verification(monkeypatch):
    monkeypatch.setenv("FEISHU_VERIFICATION_TOKEN", "secret")

    result = handle_feishu_event({"type": "url_verification", "challenge": "abc", "token": "secret"})

    assert result == {"challenge": "abc"}


def test_feishu_message_smoke(monkeypatch):
    monkeypatch.delenv("FEISHU_VERIFICATION_TOKEN", raising=False)

    result = handle_feishu_event(
        {
            "event": {
                "sender": {"sender_id": {"open_id": "ou_test"}},
                "message": {"content": '{"text":"需要从飞书消息生成需求卡片和 GCW handoff"}'},
            },
            "repo": "wangrenzhu-ola/GJarvis",
        }
    )

    assert result["ok"] is True
    assert result["adapter"] == "feishu"
    assert "dry-run" in result["reply_text"]
    assert result["conversation"]["card"]["source"] == "feishu"
    assert result["conversation"]["github"]["created"] is False
