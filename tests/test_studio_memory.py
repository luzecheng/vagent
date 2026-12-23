"""Offline preference matching across disposable projects. No user assets are needed."""

from concurrent.futures import ThreadPoolExecutor
import json

import pytest

from vagent.studio import memory


def board(*, lang="zh", fps=24, series="卷卷照相馆", title="新集", video="", **shot):
    base = dict(
        id="s01", text="卷卷向右跑了三步", action="run", beat="attempt", frames=48, hold=0, zoom=1.0
    )
    return dict(title=title, lang=lang, series=series, fps=fps, video=video, shots=[dict(base, **shot)])


def learn(root, **custom):
    args = dict(
        project="Animation-Studio/Curly-1",
        board=board(),
        source="abc",
        version="base",
        shot="s01",
        patch=dict(zoom=1.2),
        verdict="accepted",
        reason="留出前方空间",
        evidence="local-review",
    )
    return memory.learn(root, **dict(args, **custom))


def recall(root, project="Animation-Studio/Curly-2", goal="", **custom):
    b = board(**custom)
    return memory.recall(root, project=project, board=b, goal=goal)[b["shots"][0]["id"]]


def test_feedback_transfer_dedup_and_forget(tmp_path):
    assert not memory.history(tmp_path) and not recall(tmp_path)
    assert not list(tmp_path.iterdir())
    event = learn(tmp_path)
    assert learn(tmp_path, reason="再次说明同一选择") == event
    assert memory.history(tmp_path) == [event]
    (suggestion,) = recall(tmp_path, id="s32")
    assert suggestion["patch"] == dict(zoom=1.2)
    assert suggestion["id"] == event["id"] and suggestion["verdict"] == "accepted"
    assert not suggestion["technical"] and suggestion["votes"] == 1 and suggestion["origin"] == "human"
    assert not recall(tmp_path, lang="en")
    assert not recall(tmp_path, beat="payoff")
    assert not recall(tmp_path, action="walk")
    assert not recall(tmp_path, project="Show", series="Another")
    assert not recall(tmp_path, zoom=1.2)
    assert memory.forget(tmp_path, event["id"])["forgotten"]
    assert not memory.forget(tmp_path, event["id"])["forgotten"]
    assert not recall(tmp_path) and not memory.history(tmp_path)


@pytest.mark.parametrize(
    "a,b,opts",
    [
        ("动画/Curly-Cinema-E05", "动画/Curly-新", {}),
        ("动画/WildHeart-S01E01", "动画/WildHeart-S01E02", {}),
        ("A", "B", {"title": "《卷卷照相馆》第 1 集"}),
        ("A", "B", {"title": "荒野之心"}),
        ("A", "B", {"video": "robot2/robot2_portrait.mp4"}),
    ],
)
def test_series_detection_across_dialects(tmp_path, a, b, opts):
    learn(tmp_path, project=a, board=board(series="", **opts))
    assert recall(tmp_path, project=b, series="", **opts)
    assert not recall(tmp_path, project="other", series="")


def test_standalone_defaults_to_project_and_global_only_by_choice(tmp_path):
    assert learn(tmp_path, project="A", board=board(series=""))["scope"] == "project"
    assert not recall(tmp_path, project="B", series="")
    assert recall(tmp_path, project="A", series="")
    learn(tmp_path, project="A", board=board(series=""), scope="global")
    assert recall(tmp_path, project="B", series="Other")
    assert not recall(tmp_path, project="B", series="Other", lang="en")


def test_anonymous_text_is_never_replayed(tmp_path):
    message = "绝密的片场台词。"
    learn(tmp_path, board=board(text=message, action="", beat=""))
    stored = (tmp_path / ".vagent-studio" / "memory" / "records.json").read_text()
    assert message not in stored
    assert not recall(tmp_path, text=message, action="", beat="")
    assert recall(tmp_path, project="Animation-Studio/Curly-1", text=message, action="", beat="")


def test_generalize_a_known_action_without_importing_old_prose(tmp_path):
    learn(tmp_path, board=board(text="卷卷扑空了", action="", beat=""))
    assert recall(tmp_path, text="球撞到木板", action="", beat="")
    assert not recall(tmp_path, text="他在草地上奔跑", action="", beat="")


def test_review_quotes_are_redacted_before_transfer(tmp_path):
    message = "卷卷小心脚下！"
    learn(tmp_path, board=board(text=message), reason=f"在「{message}」前推近，看清表情")
    assert message not in json.dumps(memory.history(tmp_path), ensure_ascii=False)
    assert recall(tmp_path)[0]["reason"] == "在「…」前推近，看清表情"


def test_pre_ai_records_keep_their_ids_and_attribution(tmp_path):
    human = learn(tmp_path)
    technical = learn(tmp_path, verdict="verified")
    path = tmp_path / ".vagent-studio" / "memory" / "records.json"
    doc = json.loads(path.read_text())
    for row in doc["rows"]:
        del row["origin"]
    doc["digest"] = memory.fingerprint(doc["rows"])
    old = json.dumps(doc)
    path.write_text(old)
    assert memory.history(tmp_path) == [technical, human]
    assert learn(tmp_path, goal="新目标") == human
    assert path.read_text() == old


def test_technical_hints_are_not_preferences_or_universal_fixes(tmp_path):
    learn(tmp_path, verdict="verified")
    (hint,) = recall(tmp_path)
    assert hint["technical"] and hint["verdict"] == "verified" and hint["origin"] == "technical"
    assert not recall(tmp_path, frames=42)
    assert not recall(tmp_path, fps=30)
    learn(tmp_path, verdict="accepted", patch=dict(zoom=1.15))
    (chosen,) = recall(tmp_path)
    assert chosen["patch"] == dict(zoom=1.15)
    assert not chosen["technical"]
    learn(tmp_path, verdict="rejected", patch=dict(zoom=1.15))
    assert all(x["patch"] != dict(zoom=1.15) for x in recall(tmp_path))
    learn(tmp_path, verdict="failed")
    assert not recall(tmp_path)


def test_ai_prefers_within_one_creative_goal_across_episodes(tmp_path):
    goal = "用动作推进喜剧节奏"
    first = learn(tmp_path, verdict="ai_preferred", goal=goal)
    assert first["origin"] == "ai" and not first["technical"]
    assert first == learn(tmp_path, verdict="ai_preferred", goal=f" {goal} ")
    assert goal not in json.dumps(memory.history(tmp_path), ensure_ascii=False)
    assert not recall(tmp_path)
    assert not recall(tmp_path, goal=" ")
    assert not recall(tmp_path, goal="静谧的抒情画面")
    assert not recall(tmp_path, goal=goal, lang="en")
    assert not recall(tmp_path, goal=goal, beat="payoff")
    assert not recall(tmp_path, goal=goal, project="Other", series="独立项目")
    (hint,) = recall(tmp_path, goal=goal, id="s24")
    assert hint["origin"] == "ai" and hint["verdict"] == "ai_preferred" and not hint["technical"]
    second = learn(tmp_path, verdict="ai_preferred", goal="静谧的抒情画面")
    assert second["id"] != first["id"]
    decline = learn(tmp_path, verdict="ai_declined", goal=goal)
    assert not recall(tmp_path, goal=goal)
    assert recall(tmp_path, goal="静谧的抒情画面")[0]["id"] == second["id"]
    memory.forget(tmp_path, decline["id"])
    assert recall(tmp_path, goal=goal)[0]["id"] == first["id"]


@pytest.mark.parametrize("verdict", ["ai_declined", "ai_preferred"])
def test_ai_requires_goal(tmp_path, verdict):
    for goal in ("", "   ", None, "x" * 1001):
        with pytest.raises(ValueError):
            learn(tmp_path, verdict=verdict, goal=goal)
    assert not list(tmp_path.iterdir())


def test_ai_outranks_technical_hint_and_defers_to_humans_and_failures(tmp_path):
    goal = "观察角色表情"
    learn(tmp_path, verdict="verified", patch=dict(zoom=1.1), goal="另一创作目标")
    for project in ("Curly-A", "Curly-B", "Curly-C"):
        learn(tmp_path, verdict="ai_preferred", project=project, goal=goal)
    assert recall(tmp_path, goal=goal)[0]["origin"] == "ai"
    assert recall(tmp_path)[0]["origin"] == "technical"
    accepted = learn(tmp_path, patch=dict(zoom=1.3), scope="global")
    learn(tmp_path, verdict="ai_declined", patch=dict(zoom=1.3), goal=goal)
    assert recall(tmp_path, goal=goal)[0]["id"] == accepted["id"]
    assert recall(tmp_path)[0]["id"] == accepted["id"]
    learn(tmp_path, verdict="failed", patch=dict(zoom=1.3))
    assert recall(tmp_path, goal=goal)[0]["origin"] == "ai"
    learn(tmp_path, verdict="failed")
    assert recall(tmp_path, goal=goal)[0]["origin"] == "technical"


def test_ai_cannot_override_rejection_or_existing_human_choice(tmp_path):
    goal = "以人物为主"
    learn(tmp_path, verdict="ai_preferred", goal=goal)
    learn(tmp_path, verdict="rejected")
    assert not recall(tmp_path, goal=goal)
    learn(tmp_path, verdict="ai_preferred", goal=goal, patch=dict(zoom=1.3))
    learn(tmp_path, verdict="verified", patch=dict(zoom=1.25))
    learn(tmp_path, patch=dict(zoom=1.0))
    assert not recall(tmp_path, goal=goal)
    assert not recall(tmp_path)


def test_automatic_vetoes_contain_only_distinct_matching_edits(tmp_path):
    target = board(id="b1")
    target["shots"].append(board(id="b2", action="jump")["shots"][0])
    args = dict(project="Curly-2", board=target)
    assert memory.vetoes(tmp_path, **args) == {"b1": [], "b2": []}
    assert not list(tmp_path.iterdir())
    learn(tmp_path, verdict="failed", patch={"zoom": 1.2})
    learn(tmp_path, verdict="failed", patch={"zoom": 1.2}, version="another")
    learn(tmp_path, verdict="rejected", patch={"hold": 5})
    learn(tmp_path, verdict="rejected", patch={"zoom": 1.1}, scope="project")
    learn(tmp_path, verdict="verified", patch={"pan_y": 0.1})
    assert memory.vetoes(tmp_path, **args) == {"b1": [{"hold": 5}, {"zoom": 1.2}], "b2": []}
    assert not memory.vetoes(tmp_path, project="Other", board=board(series="Other"))["s01"]
    assert not memory.vetoes(tmp_path, project="Curly-2", board=board(lang="en"))["s01"]


def test_ai_veto_requires_goal_and_yields_to_human_approval_only(tmp_path):
    goal = "表情特写"
    args = dict(project="Curly-2", board=board())
    learn(tmp_path, verdict="ai_declined", goal=goal)
    assert memory.vetoes(tmp_path, **args) == {"s01": []}
    assert memory.vetoes(tmp_path, **args, goal="保持全景") == {"s01": []}
    args["goal"] = goal
    assert memory.vetoes(tmp_path, **args) == {"s01": [{"zoom": 1.2}]}
    approval = learn(tmp_path)
    assert memory.vetoes(tmp_path, **args) == {"s01": []}
    assert recall(tmp_path, goal=goal)[0]["id"] == approval["id"]
    for verdict in ("failed", "rejected"):
        blocked = learn(tmp_path, verdict=verdict)
        assert memory.vetoes(tmp_path, **args) == {"s01": [{"zoom": 1.2}]}
        assert not recall(tmp_path, goal=goal)
        memory.forget(tmp_path, blocked["id"])
    memory.forget(tmp_path, approval["id"])
    assert memory.vetoes(tmp_path, **args) == {"s01": [{"zoom": 1.2}]}


def test_partial_human_approval_does_not_erase_a_combined_ai_veto(tmp_path):
    goal = "表情特写"
    args = dict(project="Curly-2", board=board(), goal=goal)
    patch = {"zoom": 1.2, "pan_x": 0.1}
    learn(tmp_path, verdict="ai_declined", patch=patch, goal=goal)
    learn(tmp_path, patch={"zoom": 1.2})
    assert memory.vetoes(tmp_path, **args) == {"s01": [patch]}
    learn(tmp_path, patch=dict(patch, hold=4))
    assert memory.vetoes(tmp_path, **args) == {"s01": []}


@pytest.mark.parametrize("verdict", ["failed", "rejected", "ai_declined"])
def test_vetoes_match_the_same_timing_and_direction_as_recall(tmp_path, verdict):
    goal = "看清跑步方向"
    patch = dict(frames=54, hold=6, zoom=1.2, gaze="画右", pan_x=0.25)
    learn(tmp_path, verdict=verdict, goal=goal, patch=patch)
    args = dict(project="Curly-2", goal=goal)
    assert memory.vetoes(tmp_path, **args, board=board()) == {"s01": [patch]}
    assert memory.vetoes(tmp_path, **args, board=board(text="向左跑")) == {
        "s01": [dict(frames=54, hold=6, zoom=1.2)]
    }
    for options in (dict(fps=30), dict(frames=60)):
        expected = [] if verdict == "failed" else [dict(zoom=1.2)]
        assert memory.vetoes(tmp_path, **args, board=board(text="向左跑", **options)) == {
            "s01": expected
        }


def test_conflicting_evidence_is_suppressed(tmp_path):
    first = learn(tmp_path)
    second = learn(tmp_path, patch=dict(zoom=1.25))
    assert not recall(tmp_path)
    # Repeated evaluation of the first shot is not a second vote.
    assert learn(tmp_path, evidence="new-report")["id"] == first["id"]
    assert not recall(tmp_path)
    learn(tmp_path, project="Animation-Studio/Curly-3")
    assert recall(tmp_path)[0]["votes"] == 2
    blocked = learn(tmp_path, verdict="rejected")
    assert recall(tmp_path)[0]["id"] == second["id"]
    memory.forget(tmp_path, blocked["id"])
    assert recall(tmp_path)[0]["patch"] == dict(zoom=1.2)


def test_timing_and_look_direction_are_not_universal(tmp_path):
    patch = dict(frames=54, hold=6, zoom=1.2, gaze="画右", pan_x=0.25)
    learn(tmp_path, patch=patch)
    assert recall(tmp_path)[0]["patch"] == patch
    assert recall(tmp_path, fps=30, text="向左跑")[0]["patch"] == dict(zoom=1.2)
    assert recall(tmp_path, frames=65)[0]["patch"] == dict(zoom=1.2, gaze="画右", pan_x=0.25)
    assert not recall(tmp_path, **patch)
    assert memory.portable(board(), "s01", dict(zoom=1.2, bridge="自由文字", clip="video.mp4")) == dict(
        zoom=1.2
    )


@pytest.mark.parametrize(
    "patch",
    [
        {"clip": "substitute.mp4"},
        {"hold": True},
        {"frames": 999},
        {"zoom": float("nan")},
        {"pan_y": 2},
        {"action": "execute('hello')"},
        {"mood": "他说了一句台词。"},
        {"zoom": 1.2, "text": "old dialogue"},
        {"gaze": "<script>"},
        {"hold": 25},
        {"frames": 24, "hold": 24},
        {"depends": ["s02"]},
        {"camera": "$(command)"},
        {},
    ],
)
def test_unsafe_preferences_are_rejected_without_writes(tmp_path, patch):
    with pytest.raises(ValueError):
        learn(tmp_path, patch=patch)
    assert not list(tmp_path.iterdir())


def test_parallel_distinct_writes_and_duplicates(tmp_path):
    def add(n):
        return learn(tmp_path, version=f"rev{n%8}")

    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = {row["id"] for row in pool.map(add, range(24))}
    assert len(ids) == 8 and len(memory.history(tmp_path)) == 8
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(lambda key: memory.forget(tmp_path, key), ids))
    assert not memory.history(tmp_path)


def test_reject_unsafe_storage_and_corruption(tmp_path):
    event = learn(tmp_path)
    file = tmp_path / ".vagent-studio" / "memory" / "records.json"
    doc = json.loads(file.read_text())
    doc["rows"][0]["verdict"] = "verified"
    file.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        memory.history(tmp_path)
    with pytest.raises(ValueError):
        memory.forget(tmp_path, event["id"])
    assert json.loads(file.read_text()) == doc


@pytest.mark.parametrize(
    "name", [".vagent-studio", ".vagent-studio/memory", ".vagent-studio/memory/records.json"]
)
def test_no_symlink_escape(tmp_path, name):
    external = tmp_path / "outside"
    external.mkdir()
    linked = tmp_path / name
    linked.parent.mkdir(parents=True, exist_ok=True)
    linked.symlink_to(external, target_is_directory=True)
    with pytest.raises((ValueError, OSError)):
        learn(tmp_path)
    with pytest.raises((ValueError, OSError)):
        memory.history(tmp_path)
    assert not list(external.iterdir())
