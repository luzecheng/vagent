import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import pytest

from story import narrate
from vagent.audio import narration
from vagent.cache import Cache
from vagent.episode import voice_review
from vagent.episode.audio_repair import _selected
from vagent.script.parse import spoken_text
from vagent.tts.base import SR, Speech, proportional_timings


def test_spoken_commands_and_product_names_have_token_boundaries():
    assert spoken_text("在开发 Vagent 视频，通过 /model 切换。", "zh") == "在开发 V agent， 视频，通过 slash model 切换。"
    assert spoken_text("这是 Vagent。", "zh") == "这是 V agent。"
    assert spoken_text("Vagent and /model.", "en") == "V agent and slash model."
    assert spoken_text("VagentX 和 /models 以及 repo/model。", "zh") == "VagentX 和 /models 以及 repo/model。"


def test_second_matching_error_tries_new_reading_then_checks_result(tmp_path, monkeypatch):
    class Provider:
        name = "cosyvoice"
        seed = 42

        def cache_identity(self):
            return {"model": "test"}

        def synth(self, text, lang, voice, speed, **kwargs):
            calls.append(text)
            return Speech(np.ones(2400, np.float32)*.2, proportional_timings(text, lang, 0, .1),
                          False, "fixture")

    calls = []
    outcomes = iter(["这个自评完成了", "这个字屏完成了", "这个视频完成了"])
    monkeypatch.setattr(narration, "_asr_error_rate", lambda *args: (0, next(outcomes)))
    monkeypatch.setattr(narration, "_align", lambda *args: None)
    monkeypatch.setattr(narration, "_reference_f0_hz", lambda *args: None)
    from vagent.qa import audio_check
    monkeypatch.setattr(audio_check, "pitch_drift_report", lambda *a, **k: {"drift_score": 0, "reason": ""})
    result = narration._synth_cached(Provider(), "这个视频完成了", "zh", "cv2:test", 1., Cache(tmp_path, "takes"))
    assert calls == ["这个视频完成了", "这个视频完成了", "这个，视频，完成了"]
    assert result.heard == "这个视频完成了"


def test_listen_reuses_verified_measurements_but_rechecks_text_and_version(tmp_path, monkeypatch):
    from vagent.qa import asr
    calls = []
    def transcribe(audio, *args):
        calls.append(len(audio))
        return "Keep going."
    monkeypatch.setattr(asr, "transcribe", transcribe)
    cache = Cache(tmp_path, "listening")
    pcm = np.zeros(SR, np.float32)
    def listen(text, audio):
        return narrate.listen([(text, audio)], "en", cache=cache)
    assert not listen("Keep going.", pcm)
    assert not listen("Keep going.", pcm.copy())
    assert listen("Completely different.", pcm)
    assert len(calls) == 1
    assert not listen("Keep going.", pcm + .1)
    monkeypatch.setattr(asr, "COMPARE_REV", asr.COMPARE_REV + 1)
    assert not listen("Keep going.", pcm)
    assert len(calls) == 3


def test_formal_render_review_binds_voice_and_timeline(tmp_path):
    (tmp_path/"build").mkdir()
    voice = tmp_path/"build/voice.wav"
    timeline = tmp_path/"timeline.json"
    voice.write_bytes(b'a')
    timeline.write_text('{}')
    (tmp_path/"qa.md").write_text('✅ legacy pass')
    voice_review.check(tmp_path)
    voice_review.mark(tmp_path, "pending")
    with pytest.raises(ValueError):
        voice_review.check(tmp_path)
    voice_review.mark(tmp_path, "passed")
    voice_review.check(tmp_path)
    voice.write_bytes(b'b')
    with pytest.raises(ValueError):
        voice_review.check(tmp_path)
    voice.write_bytes(b'a')
    timeline.write_text('{"duration":2}')
    with pytest.raises(ValueError):
        voice_review.check(tmp_path)
    voice_review.mark(tmp_path, "flagged")
    with pytest.raises(ValueError):
        voice_review.check(tmp_path)


def test_two_shots_repair_shared_sentence_once():
    rows = [{"id":1,"shot_ids":[1,2]},{"id":2,"shot_ids":[5]}]
    assert _selected({}, rows, [1,2,5], None) == rows
    with pytest.raises(ValueError):
        _selected({}, rows, [1,4], None)


def test_separate_clients_share_worker_then_expire_and_restart(tmp_path):
    engines = tmp_path/"engines"
    engines.mkdir()
    worker = engines/"fake_engine.py"
    worker.write_text("""import os, time
class torch:
    set_num_threads = staticmethod(lambda _: None)
def synth(data):
    if data.get('crash'):
        os._exit(8)
    time.sleep(.05)
    return {'pid': os.getpid(), 'value': data['value']}
""")
    code = """from vagent.tts.warm_worker import exchange
from pathlib import Path
import json,sys
w=Path(sys.argv[1])
print(json.dumps(exchange(sys.executable,w,w.parent/'log','fake',json.loads(sys.argv[2]),10,1)))"""
    env = {**os.environ, "PYTHONPATH":str(Path(__file__).resolve().parents[1]/"src")}
    def client(value, **extra):
        return subprocess.Popen([sys.executable, "-c", code, str(worker), json.dumps(dict(value=value, **extra))],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    def result(proc):
        stdout,stderr = proc.communicate(timeout=15)
        assert proc.returncode == 0,stderr
        return json.loads(stdout)
    clients = [client(n) for n in range(2)]
    a,b = map(result,clients)
    assert a["pid"] == b["pid"] and [a["value"], b["value"]] == [0,1]
    time.sleep(1.5)
    c = result(client(2))
    assert c["pid"] != b["pid"]
    failed = client(3,crash=True)
    failed.communicate(timeout=15)
    assert failed.returncode != 0
    assert result(client(4))["pid"] != c["pid"]


def test_robot_stops_before_picture_work_on_flagged_voice(tmp_path, monkeypatch):
    from robotfilm import robot_story
    (tmp_path / "build").mkdir()
    calls = []
    monkeypatch.setattr(robot_story, "_render", lambda folder, args: calls.append(args.lang))
    voice_review.mark(tmp_path, "flagged")
    with pytest.raises(ValueError, match="中文旁白"):
        robot_story.main([str(tmp_path), "--lang", "zh"])
    assert calls == []
    robot_story.main([str(tmp_path), "--lang", "en"])
    assert calls == ["en"]
