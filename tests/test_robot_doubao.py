"""Robot voice defaults, with no service calls or personal recordings."""
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from story import narrate
from vagent import config
from vagent.episode import audio_repair
from vagent.tts import doubao
from vagent.tts.base import SR


@pytest.fixture
def robot(tmp_path):
    (tmp_path / "robot2").mkdir()
    (tmp_path / "robot2/beats.py").touch()
    return {"shots": [
        dict(id=1, act="问题", scene="walk", narration="你好。", narration_en="Hello."),
        dict(id=2, act="问题", scene="walk", narration="再见。", narration_en="Bye."),
    ]}


@pytest.mark.parametrize("lang,mode", [("zh", "final"), ("en", "config")])
def test_robot_voice_and_cache(tmp_path, robot, monkeypatch, lang, mode):
    cfg = config.load({"paths": {"cache": str(tmp_path / "cache")}})
    doubao.robot_default(cfg, tmp_path, robot, lang, mode)
    calls = []

    def cli(*args):
        calls.append(args[0])
        if args[0] == "saas":
            return {"status": "ok", "balances": [dict(code="Free_API_Package_20000_text_words_volc.seedtts.default",
                    resource_id="volc.seedtts.default", crop_type="text_words", state="active", remaining_amount=5000)]}
        def arg(name):
            return args[args.index(name) + 1]

        assert arg("--speaker") == "zh_male_yuanboxiaoshu_uranus_bigtts"
        assert arg("--model") == arg("--resource-id") == "seed-tts-2.0"
        assert arg("--speech-rate") == "-6"
        assert arg("--instruction") == doubao.INSTRUCTIONS[lang]
        text = Path(arg("--text-file")).read_text()
        assert text == ("你好。再见。" if lang == "zh" else "Hello. Bye.")
        sf.write(arg("--output"), np.full(SR * 2, 0.1), SR)
        tokens = ["你", "好。", "再", "见。"] if lang == "zh" else ["Hello.", "Bye."]
        words = [dict(word=t, startTime=i * .4, endTime=(i + 1) * .4) for i, t in enumerate(tokens)]
        return {"status": "success", "result": {"sentences": [{"words": []}, {"words": words}]}}

    monkeypatch.setattr(doubao, "_cli", cli)
    for hits in (0, 1):
        _, tl = narrate.narrate(robot, cfg, lang=lang)
        assert tl["tts_engine"]["voice"] == doubao.VOICE and tl["tts_engine"]["mode"] == "final"
        assert tl["tts_cache"]["hits"] == hits
        assert tl["sentences"][0]["exact"]
        assert tl["sentences"][0]["shot_ids"] == [1, 2]
    assert calls == ["saas", "tts"]


def test_hold_is_not_swallowed(robot):
    shots = robot["shots"]
    shots[0]["hold"] = 5
    for lang in ("zh", "en"):
        full, bounds = narrate.narration_layout(shots, lang)
        assert len(narrate.narration_spans(full, bounds, shots, lang, connected=True)) == 2


def test_local_modes_dialogue_and_non_robot_unchanged(tmp_path, robot):
    cfg = {"tts": {"zh": {}, "en": {}}}
    for mode in ("fast", "kokoro", "cosyvoice"):
        doubao.robot_default(cfg, tmp_path, robot, "zh", mode)
    doubao.robot_default(cfg, tmp_path.parent, robot, "zh", "final")
    doubao.robot_default(cfg, tmp_path, dict(robot, cast={"son": {}}), "en", "config")
    assert cfg["tts"] == {"zh": {}, "en": {}}


def test_no_fallback_when_no_free_pack(monkeypatch):
    def cli(*args):
        assert args[0] == "saas"
        return {"status": "ok", "balances": []}

    monkeypatch.setattr(doubao, "_cli", cli)
    with pytest.raises(RuntimeError, match="免费额度"):
        doubao.DoubaoProvider().synth("测试", "zh", doubao.VOICE, .94)


def test_no_mixing_old_voice_on_repair(tmp_path, robot):
    (tmp_path / "timeline.json").write_text(json.dumps({"tts_engine": {"voice": "cv2:me"}}))
    with pytest.raises(ValueError, match="混用音色"):
        audio_repair._takes(tmp_path, robot, "zh", config.load())
