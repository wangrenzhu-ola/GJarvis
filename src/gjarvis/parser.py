from __future__ import annotations

import re

from .models import DemandCard, Priority

_VALID_PRIORITIES: set[str] = {"low", "medium", "high"}
_ORAL_PREFIX_RE = re.compile(
    r"^(请|帮我|帮忙|麻烦|需要|想要|我要|我们需要|做一个|实现一个|开发一个|建设一个|希望|希望能)+[：:，,。\s]*"
)
_SPLIT_RE = re.compile(r"[\n；;。.!?！？]+|(?:，|,|、)|(?:并且|以及|同时|然后|并|和|且)")
_SCOPE_PREFIX_RE = re.compile(r"^(需要|要|能够|可以|支持|实现|完成|具备|提供|用于|给|为|把|将|从|对)[：:，,\s]*")


def parse_demand(
    text: str,
    *,
    source: str | None = None,
    priority: str = "medium",
    requester: str | None = None,
    acceptance: list[str] | None = None,
    labels: list[str] | None = None,
) -> DemandCard:
    """Convert natural-language demand text into a structured demand card.

    The MVP intentionally uses deterministic heuristics instead of a network LLM,
    keeping the parser predictable, testable, and safe for offline usage.
    """

    raw_text = _normalize_text(text)
    if not raw_text:
        raise ValueError("Demand text is empty. Provide text directly or via --file.")

    priority_value = _normalize_priority(priority)
    source_value = (source or "cli").strip() or "cli"
    title = _build_title(raw_text)
    scope = _extract_scope(raw_text)
    acceptance_criteria = _normalize_list(acceptance) or _acceptance_from_scope(scope)
    non_goals = _default_non_goals()
    demand_labels = _build_labels(priority_value, labels)
    background = (
        f"用户通过 `{source_value}` 提出需求。MVP 将该自然语言输入结构化为可审阅的 "
        "GitHub Issue 草稿，并保留人工确认与 GCW 交接入口。"
    )

    return DemandCard(
        title=title,
        background=background,
        scope=scope,
        acceptance_criteria=acceptance_criteria,
        non_goals=non_goals,
        priority=priority_value,
        labels=demand_labels,
        source=source_value,
        raw_text=raw_text,
        requester=requester,
    )


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _normalize_priority(priority: str) -> Priority:
    value = (priority or "medium").strip().lower()
    if value not in _VALID_PRIORITIES:
        raise ValueError("priority must be one of: low, medium, high")
    return value  # type: ignore[return-value]


def _build_title(text: str) -> str:
    first_sentence = re.split(r"[。.!?！？\n]", text, maxsplit=1)[0]
    cleaned = _ORAL_PREFIX_RE.sub("", first_sentence).strip(" ，,：:")
    # If the first sentence is still long, prefer the leading product/action phrase.
    for marker in ("，需要", ",需要", " 需要", "，并", ",并", "，支持", ",支持"):
        if marker in cleaned:
            cleaned = cleaned.split(marker, 1)[0].strip()
            break
    if len(cleaned) > 42:
        cleaned = cleaned[:42].rstrip(" ，,：:") + "..."
    return cleaned or text[:42]


def _extract_scope(text: str) -> list[str]:
    clauses = [_clean_clause(part) for part in _SPLIT_RE.split(text)]
    clauses = [part for part in clauses if part]

    scoped: list[str] = []
    for clause in clauses:
        if _looks_like_scope(clause):
            scoped.append(_scope_prefix_cleanup(clause))

    if not scoped:
        scoped = [_scope_prefix_cleanup(clauses[0])] if clauses else [text]

    return _dedupe_preserve_order(scoped)[:8]


def _clean_clause(clause: str) -> str:
    value = (clause or "").strip(" \t\r\n-•，,。；;：:")
    value = _ORAL_PREFIX_RE.sub("", value).strip(" ，,：:")
    return value


def _looks_like_scope(clause: str) -> bool:
    if len(clause) < 2:
        return False
    action_words = (
        "读取",
        "生成",
        "发送",
        "创建",
        "同步",
        "整理",
        "输出",
        "支持",
        "接入",
        "解析",
        "转换",
        "通知",
        "展示",
        "管理",
        "自动",
        "需求",
        "Issue",
        "issue",
        "GCW",
        "飞书",
    )
    return clause.startswith(("需要", "支持", "实现", "从", "把", "将", "给", "为", "做", "创建")) or any(
        word in clause for word in action_words
    )


def _scope_prefix_cleanup(clause: str) -> str:
    value = _SCOPE_PREFIX_RE.sub("", clause).strip(" ，,：:")
    return value or clause


def _acceptance_from_scope(scope: list[str]) -> list[str]:
    criteria: list[str] = []
    for item in scope:
        normalized = item.rstrip("。.")
        if normalized.startswith("能") or normalized.startswith("可以"):
            criteria.append(normalized)
        else:
            criteria.append(f"能完成：{normalized}")
    if not criteria:
        criteria.append("能基于输入需求生成可审阅的结构化 Issue 草稿")
    return criteria


def _normalize_list(items: list[str] | None) -> list[str]:
    if not items:
        return []
    normalized: list[str] = []
    for item in items:
        for part in re.split(r"\n|;|；", item):
            cleaned = part.strip(" \t\r\n-•")
            if cleaned:
                normalized.append(cleaned)
    return _dedupe_preserve_order(normalized)


def _default_non_goals() -> list[str]:
    return [
        "MVP 不实现复杂权限、审批和审计系统",
        "MVP 不直接替代 Hermes/GCW 执行链路，只输出 handoff 指令",
        "MVP 不接入完整多渠道 IM 网关，后续再扩展 Feishu/Weixin/Hermes Gateway",
    ]


def _build_labels(priority: Priority, extra_labels: list[str] | None) -> list[str]:
    labels = ["demand", "gcw", "mvp", f"priority-{priority}"]
    labels.extend(_normalize_list(extra_labels))
    return _dedupe_preserve_order(labels)


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        value = item.strip()
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result
