from __future__ import annotations

import json
import os
from typing import Any

from .workflow import build_conversation_response


def verify_feishu_token(payload: dict[str, Any], expected_token: str | None = None) -> None:
    expected = expected_token if expected_token is not None else os.environ.get("FEISHU_VERIFICATION_TOKEN")
    if expected and payload.get("token") != expected:
        raise PermissionError("invalid Feishu verification token")


def handle_feishu_event(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle Feishu/Lark bot callbacks using a stdlib-only smoke-compatible adapter.

    Supported paths:
    - URL verification challenge: returns `{challenge}` unchanged;
    - message callback: extracts text and feeds the conversation workflow;
    - simplified smoke payload: accepts top-level `text`/`message`.
    """

    verify_feishu_token(payload)

    if payload.get("type") == "url_verification" and payload.get("challenge"):
        return {"challenge": payload["challenge"]}

    text = extract_text(payload)
    requester = extract_requester(payload)
    conversation_payload = {
        "text": text,
        "source": "feishu",
        "requester": requester,
        "priority": payload.get("priority") or "medium",
        "repo": payload.get("repo") or os.environ.get("GJARVIS_DEFAULT_REPO"),
        "issue_url": payload.get("issue_url"),
        "yes": False,
    }
    result = build_conversation_response(conversation_payload)
    return {
        "ok": True,
        "adapter": "feishu",
        "reply_text": build_reply_text(result),
        "conversation": result,
    }


def extract_text(payload: dict[str, Any]) -> str:
    for key in ("text", "message", "demand"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value

    event = payload.get("event") if isinstance(payload.get("event"), dict) else {}
    message = event.get("message") if isinstance(event.get("message"), dict) else {}
    content = message.get("content")
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
            if isinstance(parsed, dict) and isinstance(parsed.get("text"), str):
                return parsed["text"]
        except json.JSONDecodeError:
            if content.strip():
                return content
    raise ValueError("Feishu event does not contain text content")


def extract_requester(payload: dict[str, Any]) -> str | None:
    if payload.get("requester"):
        return str(payload["requester"])
    event = payload.get("event") if isinstance(payload.get("event"), dict) else {}
    sender = event.get("sender") if isinstance(event.get("sender"), dict) else {}
    sender_id = sender.get("sender_id") if isinstance(sender.get("sender_id"), dict) else {}
    return sender_id.get("open_id") or sender_id.get("user_id")


def build_reply_text(result: dict[str, Any]) -> str:
    issue = result["issue"]
    gcw = result["gcw"]
    return "\n".join(
        [
            "GJarvis 已生成需求卡片与 Issue 草稿（dry-run，未写 GitHub）。",
            f"Title: {issue['title']}",
            f"Labels: {', '.join(issue['labels'])}",
            f"GCW: {gcw['command']}",
        ]
    )
