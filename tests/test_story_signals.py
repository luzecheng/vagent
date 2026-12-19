"""Observable story risks are separate from any viewer or editorial verdict."""

import json

import pytest

from vagent.animation.story_signals import signals


def episode(number=7, **patch):
    shots = [
        ("setup", "取景框出现小鸭", "鸭嘴长出一根触须"),
        ("setup", "啾啾瞪着触须", "触须点头"),
        ("attempt", "卷卷伸手一摸", "瓢虫飞起"),
        ("attempt", "啾啾用翅膀接住", "瓢虫钻到翅膀里"),
        ("escalation", "啾啾打喷嚏", "瓢虫撞到镜头"),
        ("escalation", "卷卷拿起擦镜布", "瓢虫在布里睡着了"),
        ("payoff", "相纸落上木桌", "两人给瓢虫盖被子"),
    ]
    board = dict(
        episode=number,
        title=f"卷卷照相馆 {number:02} · 红鼻子",
        series="卷卷照相馆",
        duration=63,
        premise="摄影师拿擦镜布给瓢虫当被子。",
        shots=[
            dict(id=f"s{i}", beat=beat, start=i * 9, text=text, result=result)
            for i, (beat, text, result) in enumerate(shots)
        ],
    )
    return dict(board, **patch)


def record(root, folder, board):
    path = root / folder / "rendered.json"
    path.parent.mkdir()
    path.write_text(json.dumps(board, ensure_ascii=False))
    return path


def risks(root, board):
    return {item["code"]: item for item in signals(root, board)["risks"]}


def test_short_is_a_scope_warning_only(tmp_path):
    board = episode()
    assert signals(tmp_path / "current", board)["risks"] == []
    board["duration"] = 59.9
    assert set(risks(tmp_path / "current", board)) == {"short_episode"}
    board["edition"] = "short"
    assert risks(tmp_path / "current", board) == {}
    board["shots"][4]["result"] = board["shots"][3]["result"]
    assert set(risks(tmp_path / "current", board)) == {"repeated_result"}


def test_numbered_repeats_and_long_hold_dont_supply_turns(tmp_path):
    board = episode(duration=90)
    for i, s in enumerate(board["shots"]):
        s["result"] = f"第{i + 1}次，触须点头！"
    result = signals(tmp_path / "current", board)
    assert result["facts"]["distinct_results"] == 1
    assert result["facts"]["repeated_seconds"] == 81
    assert {r["code"] for r in result["risks"]} == {"padding", "weak_turn", "repeated_result"}
    assert all(r["shots"] and r["action"] for r in result["risks"])
    assert risks(tmp_path / "current", episode(duration=90))["padding"]["shots"] == ["s6"]


@pytest.mark.parametrize("beat", ["escalation", "choice"])
def test_restatement_does_not_supply_a_consequence(tmp_path, beat):
    board = episode()
    for row in board["shots"][4:6]:
        row.update(beat=beat, result=row["text"] + "。")
    assert risks(tmp_path / "current", board)["weak_turn"]["shots"] == ["s4", "s5"]


def test_recent_finished_prior_cuts_are_distinct_and_read_only(tmp_path):
    root = tmp_path / "Curly-current"
    board = episode(10, reference="Curly-V2")
    for i in (1, 5, 7, 8, 10, 11):
        record(tmp_path, f"Curly-S01E{i:02}", episode(i))
    special = record(tmp_path, "Curly-V2", episode(7, title="认可版"))
    before = special.read_bytes()
    record(tmp_path, "Curly-legacy", dict(title="卷卷照相馆 06 · 测试", shots=[{"text": "小鸭来拍照"}]))
    record(tmp_path, "Curly-draft", episode(9, production="animatic"))
    record(tmp_path, "Curly-another", episode(9, series="荒野之心"))
    record(tmp_path, "Curly-broken", episode(9)).write_text("{")
    outside = record(tmp_path, "unrelated", episode(9))
    (tmp_path / "Curly-folder-link").symlink_to(outside.parent, target_is_directory=True)
    (tmp_path / "Curly-file-link").mkdir()
    (tmp_path / "Curly-file-link/rendered.json").symlink_to(outside)
    out = signals(root, board)
    assert [r["episode"] for r in out["history"]] == [8, 7, 6, 5, 1]
    assert out["history"][1]["title"] == "认可版"
    assert out["history"][2]["premise"] == "小鸭来拍照"
    assert out["history"][0]["turn"] == "卷卷拿起擦镜布"
    assert out["history"][0]["ending"] == "两人给瓢虫盖被子"
    assert special.read_bytes() == before and not root.exists()
    assert {r["code"] for r in out["risks"]} == {"reused_story", "repeated_pattern"}


def test_recurring_staging_vs_the_same_plot(tmp_path):
    root = tmp_path / "Curly-current"
    record(tmp_path, "Curly-05", episode(5))
    record(tmp_path, "Curly-06", episode(6))
    board = episode(7, premise="谁来做摄影师？")
    assert "reused_story" in risks(root, board)
    for row, new in zip(board["shots"], "甲乙丙丁戊己庚"):
        row["result"] = "相纸上的客人变成了" + new
    assert "动作描述" in risks(root, board)["reused_story"]["reason"]
    for row, new in zip(board["shots"][1:6], "甲乙丙丁戊"):
        row["text"] = "卷卷和啾啾看向" + new
    assert set(risks(root, board)) == {"repeated_pattern"}


def test_curly_reference_does_not_apply_to_other_shows(tmp_path):
    other = episode(series="荒野之心", duration=59)
    assert signals(tmp_path / "new", other) == dict(history=[], risks=[], facts={})
