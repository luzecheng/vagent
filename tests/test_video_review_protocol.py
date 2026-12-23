"""Offline contract checks for full-video review responses and replay."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from vagent.qa import video_review as vr


CLEAN = {"verdict": "pass", "audio_sync_ok": True, "motion_smooth_ok": True, "flaws": []}
FLAW = {
    "timestamp": "00:01.5", "problem": "Caption overlaps face", "fix": "Move caption down",
    "severity": "low", "category": "caption_layout",
}


def _normalize(raw):
    return vr.normalize_watch_result(raw, provider="test", elapsed_s=0.1)


@pytest.mark.parametrize("field", CLEAN)
def test_partial_verdict_cannot_pass(field):
    raw = CLEAN.copy()
    del raw[field]
    with pytest.raises(vr.VideoReviewError):
        _normalize(raw)


@pytest.mark.parametrize("changes", [
    {"verdict": "unknown"}, {"verdict": ["pass"]}, {"audio_sync_ok": "false"},
    {"motion_smooth_ok": 1}, {"audio_sync_ok": None}, {"flaws": None},
    {"flaws": [None]}, {"flaws": [{}]}, {"flaws": "none"},
    {"issues": [FLAW]}, {"findings": [FLAW]}, {"error": "unavailable"},
    {"status": "cancelled"}, {"ok": "false"}, {"summary": ["not reviewed"]},
    {"flaws": [{**FLAW, "timestamp": "unknown"}]},
    {"flaws": [{**FLAW, "timestamp": -1}]},
    {"flaws": [{**FLAW, "timestamp": -0.001}]},
    {"flaws": [{**FLAW, "timestamp": True}]},
    {"flaws": [{**FLAW, "problem": 4}]},
    {"flaws": [{**FLAW, "fix": ""}]},
])
def test_invalid_or_contradictory_fields_are_rejected(changes):
    with pytest.raises(vr.VideoReviewError):
        _normalize({**CLEAN, **changes})


@pytest.mark.parametrize("changes", [
    {"verdict": "fix"}, {"audio_sync_ok": False}, {"motion_smooth_ok": False},
    {"flaws": [FLAW]},
])
def test_fix_and_negative_evidence_override_pass(changes):
    assert _normalize({**CLEAN, **changes})["verdict"] == "fix"


def test_explicit_clean_pass_and_timestamped_fixes():
    assert _normalize(CLEAN)["verdict"] == "pass"
    result = _normalize({**CLEAN, "verdict": "fix", "flaws": [FLAW]})
    assert result["flaws"][0]["timestamp_s"] == 1.5
    assert result["flaws"][0]["problem"] == FLAW["problem"]


@pytest.mark.parametrize("tool", [False, True])
def test_watch_rounds_cover_action_and_reveal_even_when_motion_is_smooth(tool):
    prompts = [vr._build_watch_prompt(Path("film.mp4"), lang="zh", round_index=i,
                                      duration_s=95, use_read_file_tool=tool) for i in (1, 2)]
    for prompt in prompts:
        for detail in ("同一物体", "接触前", "落脚", "黑边", "切头", "提前入镜", "逐帧"):
            assert detail in prompt
        assert "无法确认" in prompt and "fix" in prompt
    assert "本轮重点看因果" in prompts[0]
    assert "本轮重点看接触" in prompts[1]


@pytest.mark.parametrize("template", [
    "[%s]", "not reviewed %s", "%s trailing", '{"partial":%s',
    '{"verdict":"fix",%s', '{"summary":NaN,%s',
])
def test_extractor_never_salvages_ambiguous_json(template):
    text = json.dumps(CLEAN)
    if template.endswith(",%s"):
        text = text[1:]
    assert vr._extract_json_obj(template % text) is None


def test_extractor_accepts_one_complete_review_or_agy_result():
    text = json.dumps(CLEAN)
    fenced = f"```json\n{text}\n```"
    for response in (text, fenced, json.dumps({"result": fenced})):
        assert vr._extract_json_obj(response) == CLEAN
    assert vr._extract_json_obj(text + text) is None
    assert vr._extract_json_obj(json.dumps({"result": text, "is_error": True})) is None
    assert vr._extract_json_obj(json.dumps({"result": text, "verdict": "fix"})) is None
    assert vr._extract_json_obj(json.dumps({"result": text, "ok": False})) is None


def _watch(adapter, round_index=1, movie=Path("synthetic.mp4")):
    return adapter.watch(movie, lang="en", round_index=round_index, duration_s=2.0)


def _replay(tmp_path, data):
    path = tmp_path / "review.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return vr.JsonVideoReviewAdapter(path)


@pytest.mark.parametrize("data", [CLEAN, [CLEAN], {"rounds": [CLEAN]}])
def test_single_review_cannot_supply_two_passes(tmp_path, data):
    adapter = _replay(tmp_path, data)
    assert _watch(adapter)["verdict"] == "pass"
    with pytest.raises(vr.VideoReviewError):
        _watch(adapter, 2)


def test_replay_consumes_each_round_once_in_order(tmp_path):
    adapter = _replay(tmp_path, [{**CLEAN, "verdict": "fix"}, CLEAN])
    assert _watch(adapter)["verdict"] == "fix"
    with pytest.raises(vr.VideoReviewError):
        _watch(adapter, 1)
    assert _watch(adapter, 2)["verdict"] == "pass"
    with pytest.raises(vr.VideoReviewError):
        _watch(adapter, 3)


def test_replay_cannot_reload_replaced_file_or_repeat_round_number(tmp_path):
    adapter = _replay(tmp_path, {"rounds": [dict(CLEAN, round=1), dict(CLEAN, round=1)]})
    assert _watch(adapter)["verdict"] == "pass"
    adapter.json_path.write_text(json.dumps([CLEAN, CLEAN]), encoding="utf-8")
    with pytest.raises(vr.VideoReviewError):
        _watch(adapter, 2)


@pytest.mark.parametrize("data", [[], {"rounds": []}, {"rounds": None}, {**CLEAN, "round": 2}])
def test_replay_rejects_missing_first_round(tmp_path, data):
    with pytest.raises(vr.VideoReviewError):
        _watch(_replay(tmp_path, data))


@pytest.mark.parametrize("data", [b"{", b"\xff", b'{"verdict":"fix",' + json.dumps(CLEAN).encode()[1:]])
def test_invalid_replay_files_raise_protocol_error(tmp_path, data):
    path = tmp_path / "bad.json"
    path.write_bytes(data)
    with pytest.raises(vr.VideoReviewError):
        _watch(vr.JsonVideoReviewAdapter(path))


@pytest.mark.parametrize("provider,missing", [
    ("auto", True), ("gemini", True), ("typo", False), ("json", False), ("", False),
])
def test_invalid_backend_or_missing_replay_never_selects_a_live_service(tmp_path, monkeypatch, provider, missing):
    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected live backend selection")

    monkeypatch.setattr(vr, "GeminiVideoReviewAdapter", unexpected)
    with pytest.raises(vr.VideoReviewError):
        vr.resolve_video_review_adapter(provider, review_json=tmp_path / "missing.json" if missing else None)


@pytest.mark.parametrize("maximum,required", [
    (3, 0), (3, 1), (1, 2), (2, 3), (3, True), (3.0, 2), (3, "2"),
])
def test_invalid_review_limits(maximum, required):
    with pytest.raises(vr.VideoReviewError):
        vr.validate_review_limits(maximum, required)


def test_valid_review_limits():
    assert vr.validate_review_limits(2, 2) is None
    assert vr.validate_review_limits(4, 3) is None


def _provider_response(tmp_path, monkeypatch, provider, data):
    movie = tmp_path / "synthetic.mp4"
    movie.write_bytes(b"synthetic")
    if provider == "gemini":
        adapter = vr.GeminiVideoReviewAdapter(api_key="test", model="test")
    else:
        adapter = vr.OpenAIVideoReviewAdapter(api_key="test", base_url="https://example.invalid", model="test")
        monkeypatch.setattr(adapter, "_upload_file", lambda _: "synthetic")
        monkeypatch.setattr(adapter, "_delete_file", lambda _: None)
    monkeypatch.setattr(vr.urllib.request, "urlopen", lambda *args, **kwargs: io.BytesIO(json.dumps(data).encode()))
    return _watch(adapter, movie=movie)


_CANDIDATE = {"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(CLEAN)}]}}
_OUTPUT = {"type": "message", "content": [{"type": "output_text", "text": json.dumps(CLEAN)}]}


@pytest.mark.parametrize("provider,data", [
    ("gemini", {"candidates": [_CANDIDATE]}),
    ("openai", {"status": "completed", "output": [_OUTPUT]}),
    ("openai", {"status": "completed", "output_text": json.dumps(CLEAN)}),
])
def test_complete_provider_responses(tmp_path, monkeypatch, provider, data):
    assert _provider_response(tmp_path, monkeypatch, provider, data)["verdict"] == "pass"


@pytest.mark.parametrize("provider,data", [
    ("gemini", {"candidates": [None]}),
    ("gemini", {"candidates": [{**_CANDIDATE, "finishReason": "MAX_TOKENS"}]}),
    ("gemini", {"candidates": [_CANDIDATE, _CANDIDATE]}),
    ("openai", {"status": "incomplete", "output": [_OUTPUT]}),
    ("openai", {"status": "completed", "error": "failed", "output_text": json.dumps(CLEAN)}),
    ("openai", {"status": "completed", "output_text": json.dumps(CLEAN),
                "output": [{**_OUTPUT, "status": "incomplete"}]}),
    ("openai", {"status": "completed", "output_text": json.dumps(dict(CLEAN, verdict="fix")),
                "output": [_OUTPUT]}),
    ("openai", {"status": "completed", "output": [
        {"type": "message", "content": [{"type": "refusal", "text": json.dumps(CLEAN)}]}
    ]}),
])
def test_bad_provider_response_cannot_supply_a_pass(tmp_path, monkeypatch, provider, data):
    with pytest.raises(vr.VideoReviewError):
        _provider_response(tmp_path, monkeypatch, provider, data)
