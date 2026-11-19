from robotfilm.diagram_planner import plan, review_plan, suggest_prop_roles


def test_investment_language_gets_semantic_motifs_and_timed_sequence():
    timeline = {"shots": [
        {"id": 5, "start": 0, "end": 8, "narration": "短期来看，资产价格会受到情绪影响，恐慌时可能大幅下跌。",
         "subs": [{"start": 0, "end": 3, "text": "资产价格"}, {"start": 3, "end": 8, "text": "恐慌下跌"}]},
        {"id": 6, "start": 8, "end": 16, "narration": "真正决定价值的是背后的需求、稀缺性、生产能力，以及持续创造价值的能力。",
         "subs": [{"start": 10, "end": 12, "text": "需求"}, {"start": 12, "end": 14, "text": "稀缺性 生产能力"},
                  {"start": 14, "end": 16, "text": "持续创造"}]},
    ]}
    data = plan(timeline, None, "zh", timeline["shots"][0]["narration"])
    assert data["plans"][0]["motif"] == "price_labeled_wave"
    assert data["plans"][1]["motif"] == "value_drivers_sequence"
    assert data["plans"][1]["arrow_policy"] == "none"
    assert data["plans"][1]["prop_roles"] == ["demand_order", "scarcity_stock", "value_output"]
    assert [a["action"] for a in data["plans"][1]["actions"]] == [
        "order_queue", "limited_inventory", "visible_output"]


def test_new_script_can_skip_ambiguous_diagram():
    data = plan({"shots": [{"id": 1, "start": 0, "end": 4, "narration": "今天阳光很好。"}]}, None)
    assert data["plans"][0]["enabled"] is False


def test_review_flags_object_semantic_drift_and_unsupported_arrow():
    timeline = {"shots": [
        {"id": 1, "start": 0, "end": 4, "narration": "需求增加。"},
        {"id": 2, "start": 4, "end": 8, "narration": "生产能力提高。"},
    ]}
    data = plan(timeline, None)
    # Make the conflict explicit to exercise the whole-film review independently.
    data["plans"][1]["objects"] = ["订单卡片"]
    data["plans"][1]["arrow_policy"] = "explicit"
    data["plans"][1]["relation"] = "并列展示"
    from robotfilm.diagram_planner import DiagramIntent
    items = [DiagramIntent(**item) for item in data["plans"]]
    review = review_plan(items)
    codes = {item["code"] for item in review.issues}
    assert "DGRAM001" in codes
    assert "DGRAM002" in codes


def test_prop_role_suggestion_only_autofills_unique_candidate():
    data = {"plans": [{"prop_roles": ["demand_order", "scarcity_stock", "value_output"]}]}
    result = suggest_prop_roles(data, ["order_card", "limited_stock", "factory"])
    assert result["suggested_mapping"] == {
        "demand_order": "order_card", "scarcity_stock": "limited_stock", "value_output": "factory",
    }
    assert result["unresolved"] == {}


def test_prop_role_suggestion_keeps_ambiguous_candidates_unresolved():
    result = suggest_prop_roles({"plans": [{"prop_roles": ["value_output"]}]}, ["factory", "product"])
    assert result["suggested_mapping"] == {}
    assert result["unresolved"]["value_output"] == ["factory", "product"]
