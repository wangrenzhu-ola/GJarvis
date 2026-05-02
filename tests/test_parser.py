from gjarvis.parser import parse_demand


def test_parse_demand_generates_required_fields():
    card = parse_demand(
        "帮我做一个面向运营同学的模型效果日报自动生成工具，需要从评测表读取数据、生成摘要并发到飞书",
        source="feishu",
        priority="high",
        requester="demo-user",
    )

    assert card.title
    assert "模型效果日报" in card.title
    assert card.background
    assert card.scope
    assert card.acceptance_criteria
    assert card.non_goals
    assert card.priority == "high"
    assert "priority-high" in card.labels
    assert card.source == "feishu"
    assert card.requester == "demo-user"


def test_parse_demand_acceptance_override_and_labels():
    card = parse_demand(
        "需要把客户反馈整理成需求池并创建 GitHub Issue",
        acceptance=["能输出需求池", "能创建 Issue"],
        labels=["customer-feedback"],
    )

    assert card.acceptance_criteria == ["能输出需求池", "能创建 Issue"]
    assert "customer-feedback" in card.labels
