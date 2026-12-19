"""Regression tests for bounded visual observations, independent of human preferences."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path

import pytest

from vagent.studio import visual_memory as vm

STORE = Path(".vagent-studio/visual-memory/records.json")
SCOPE = dict(series="卷卷照相馆", project="Animation-Studio/卷卷 11", shot="s03")


def save(root, **overrides):
    params = dict(
        **SCOPE,
        category="style",
        outcome="improved",
        source="verifier",
        frame=62,
        finding="小鸭眼睛被帽檐遮住，轮廓不清。",
        reason="同帧对比后，能看清视线转向。",
        evidence="A" * 64,
        patch={"shift_y": 0.015},
    )
    return vm.remember(root, **dict(params, **overrides))


def test_evidence_and_user_preferences_are_separate_and_reversible(tmp_path):
    assert vm.history(tmp_path) == vm.recall(tmp_path, **SCOPE) == []
    assert not list(tmp_path.iterdir())
    prefs = tmp_path / ".vagent-studio/memory/records.json"
    prefs.parent.mkdir(parents=True)
    prefs.write_text("human fixture")
    result = save(tmp_path)
    assert result["origin"] == "ai" and result["source"] == "verifier"
    assert result["evidence"] == "a" * 64
    assert save(tmp_path, reason="再次审看这两帧", evidence="a" * 64) == result
    assert vm.history(tmp_path) == [result] == vm.recall(tmp_path, **SCOPE)
    assert (tmp_path / STORE).stat().st_mode & 0o077 == 0
    assert vm.forget(tmp_path, result["id"])["forgotten"]
    assert not vm.forget(tmp_path, result["id"])["forgotten"]
    assert vm.history(tmp_path) == []
    assert prefs.read_text() == "human fixture"


def test_context_transfer_can_include_success_disagreement_and_failure(tmp_path):
    old = "Animation-Studio/卷卷 10"
    style = save(tmp_path, project=old, context={"camera": "close", "text": "绝密台词，暖光照进窗台。"})
    failure = save(
        tmp_path,
        category="failure",
        outcome="rejected",
        project=old,
        shot="s10",
        context="暖色特写",
        frame=78,
        patch={"lens": 1.08},
    )
    save(tmp_path, project=old, shot="s03", context="夜间奔跑全景", frame=86)
    save(tmp_path, series="另一部剧", context="暖色特写", frame=90)
    unsure = save(
        tmp_path,
        category="performance",
        outcome="unresolved",
        patch={},
        source="performance",
        reason="未能确定两个动作是否连续",
        frame=82,
        context="毛毡角色抬眼",
    )
    hits = vm.recall(tmp_path, **SCOPE, context={"camera": "近景", "style": "warm"})
    assert hits == [unsure, failure, style]
    assert hits[1]["patch"] == {"lens": 1.08}
    assert hits[2]["tags"] == ["close", "warm"]
    assert "绝密台词" not in (tmp_path / STORE).read_text()
    assert vm.recall(tmp_path, **SCOPE, limit=1) == [unsure]
    assert vm.recall(tmp_path, **SCOPE, limit=0) == []
    with pytest.raises(ValueError):
        vm.recall(tmp_path, **SCOPE, limit=-1)


def test_unscoped_stays_in_one_project_and_oldest_is_evicted(tmp_path, monkeypatch):
    monkeypatch.setattr(vm, "_MAX_ROWS", 2)
    old = save(tmp_path, series="")
    local = save(tmp_path, series="", frame=65, reason="A好 " * 240)
    other = save(tmp_path, series="", project="unrelated", frame=66)
    assert local["reason"] == ("A好 " * 240)[:500].rstrip()
    assert vm.history(tmp_path) == [other, local]
    assert not vm.forget(tmp_path, old["id"])["forgotten"]
    assert vm.recall(tmp_path, **dict(SCOPE, series="")) == [local]
    assert vm.recall(tmp_path, **SCOPE) == []


@pytest.mark.parametrize(
    "bad",
    [
        {"project": "/tmp/project"},
        {"project": "A/../B"},
        {"shot": "\n\0"},
        {"evidence": ""},
        {"evidence": "no frames"},
        {"evidence": "g" * 64},
        {"source": "human"},
        {"outcome": "approved"},
        {"category": "unknown"},
        {"patch": {"image": "anything"}},
        {"patch": {"shift_x": -0.046}},
        {"patch": {"lens": True}},
        {"patch": {"exposure": float("nan")}},
        {"frame": -1},
        {"frame": True},
        {"frame": 2.4},
        {"finding": ""},
        {"finding": "模型不可用"},
        {"finding": "无法读取画面"},
        {"reason": "Timeout"},
        {"reason": "traceback"},
        {"reason": "API key"},
        {"reason": "检查 /home/notes"},
        {"reason": "data:image/png;base64,"},
        {"reason": "https://example.org/"},
        {"reason": "x" * 200},
        {"reason": "相机" * 260 + "密钥"},
    ],
)
def test_bad_evidence_errors_and_private_data_leave_no_file(tmp_path, bad):
    with pytest.raises(ValueError):
        save(tmp_path, **bad)
    assert not list(tmp_path.iterdir())


def test_overlapping_writes_and_deletes(tmp_path):
    with ThreadPoolExecutor(max_workers=5) as pool:
        records = list(pool.map(lambda n: save(tmp_path, frame=n % 7), range(24)))
        ids = {row["id"] for row in records}
        assert len(vm.history(tmp_path)) == len(ids) == 7
        list(pool.map(lambda key: vm.forget(tmp_path, key), ids))
    assert vm.history(tmp_path) == []


def test_bilingual_alias_and_matching_action_outrank_newer_shot_number(tmp_path):
    event = save(
        tmp_path,
        project="Earlier",
        shot="s12",
        series="《卷卷照相馆》",
        context={"beat": "obstacle", "action": "奔跑"},
    )
    save(tmp_path, project="Earlier", series="Curly", context={"beat": "obstacle", "action": "jump"})
    opts = dict(SCOPE, series="curly", context={"action": "run", "beat": "obstacle"})
    assert vm.recall(tmp_path, **opts, limit=1) == [event]


@pytest.mark.parametrize("part", [STORE, STORE.parent, STORE.parent.parent])
def test_storage_does_not_follow_symlinks(tmp_path, part):
    link, target = tmp_path / part, tmp_path / "elsewhere"
    target.mkdir()
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises((OSError, ValueError)):
        save(tmp_path)
    with pytest.raises((OSError, ValueError)):
        vm.history(tmp_path)
    assert not list(target.iterdir())


def test_reject_corrupt_files_and_fake_provenance_even_with_checksum(tmp_path):
    first = save(tmp_path)
    path = tmp_path / STORE
    doc = json.loads(path.read_text())
    doc["rows"][0]["origin"] = "human"
    for digest in (doc["digest"], vm.fingerprint(doc["rows"])):
        doc["digest"] = digest
        path.write_text(json.dumps(doc))
        with pytest.raises(ValueError):
            save(tmp_path)
        with pytest.raises(ValueError):
            vm.forget(tmp_path, first["id"])
        assert json.loads(path.read_text()) == doc


def test_no_hardlink_overwrites(tmp_path):
    save(tmp_path)
    os.link(tmp_path / STORE, tmp_path / "other")
    with pytest.raises(ValueError):
        save(tmp_path, frame=65)
