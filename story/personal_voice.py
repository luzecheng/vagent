"""Real presenter narration with local Chinese voice cloning and stock English Kokoro."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import selectors
import subprocess
import tempfile

import numpy as np
import soundfile as sf

from vagent.tts.base import SR, Speech, proportional_timings, speech_bounds, text_units

PROVIDER = "personal_clone"
MODEL = "Qwen3-TTS-12Hz-0.6B-Base-4bit"
VOICE = "presenter_03"
DEFAULT_DIR = Path.home() / "musetalk-lab/voice_packs/presenter_03"


def declared(board: dict, lang: str) -> bool:
    """A scalar in pre-migration projects selects the presenter for both languages."""
    voice = board.get("presenter_voice")
    if isinstance(voice, dict):
        return voice.get(lang) == PROVIDER or (lang == "en" and voice.get(lang) == "kokoro")
    return voice == PROVIDER


def selected(folder: Path, board: dict, mode: str, lang: str = "zh") -> bool:
    """Only use this voice for the requested monologue. Preserve other render modes."""
    if board.get("cast") or any(s.get("speaker") for s in board["shots"]):
        return False
    if mode == "config":
        mode = (os.getenv("VAGENT_TTS_MODE") or os.getenv("VAGENT_ZH_TTS") or mode).strip().lower()
    if mode not in ("config", "final"):
        return False
    if board.get("presenter_voice"):
        return declared(board, lang)
    from vagent.episode.beats_ast import parse
    beats = folder / "robot2/beats.py"
    return beats.is_file() and parse(beats).flags.get("ACTOR") == "real_pip"


def english_spec(spec: dict) -> dict:
    """Respect a configured English Kokoro voice. Ignore stale clone/cloud settings."""
    local = spec.get("provider") == "kokoro" and spec.get("model", "v1.0") == "v1.0"
    voice = str(spec.get("voice", "")) if local else ""
    if not voice.startswith(("am_", "af_", "bm_", "bf_")):
        voice = "am_michael"
    return dict(provider="kokoro", model="v1.0", voice=voice, speed=spec.get("speed", 1.) if local else 1.,
                real_pip=True)


def compatible_take(spec: dict, engine: str, *, allow_recording: bool = True) -> bool:
    """Only reuse the selected stock English voice or a deliberate local recording."""
    if spec.get("real_pip") and spec.get("provider") == "kokoro":
        return (allow_recording and engine == "replacement") or engine == f"kokoro-{spec['model']}:{spec['voice']}"
    return True


def configure(config: dict, folder: Path, board: dict, lang: str, mode: str) -> None:
    if selected(folder, board, mode, lang):
        if lang == "en":
            config["tts"][lang] = english_spec(config["tts"].get(lang, {}))
        else:
            config["tts"][lang] = dict(provider=PROVIDER, model=MODEL, voice=VOICE, speed=1., seed=42)
    else:
        from vagent.tts.doubao import robot_default
        robot_default(config, folder, board, lang, mode)


class PersonalCloneProvider:
    """Keep one offline MLX worker per narration and use the regular sentence cache."""
    name = PROVIDER

    def __init__(self, seed=42):
        self.seed = int(seed)
        root = os.getenv("VAGENT_PERSONAL_VOICE_DIR") or DEFAULT_DIR
        self.root = Path(root).expanduser().resolve()
        self.python = Path(os.getenv("VAGENT_PERSONAL_VOICE_PYTHON") or self.root / ".venv/bin/python").expanduser()
        self.proc = None
        self.work = None
        refs = [self.root / x for x in ("ref.wav", "ref.txt")]
        weights = [self.root / MODEL / x for x in ("model.safetensors", "speech_tokenizer/model.safetensors",
                                                   "config.json", "vocab.json")]
        for path in [self.python, *refs, *weights]:
            if not path.is_file() or not path.stat().st_size:
                raise FileNotFoundError(f"本人克隆音色缺少本地文件 {path}。请检查 VAGENT_PERSONAL_VOICE_DIR，已停止配音。")
        digest = hashlib.sha256()
        for f in refs:
            digest.update(f.read_bytes())
        for w in weights:
            stat = w.stat()
            digest.update(f"{w.name}:{stat.st_size}:{stat.st_mtime_ns}".encode())
        self.voice_stamp = "personal_clone:v1:" + digest.hexdigest()

    def cache_identity(self):
        return dict(provider=self.name, model=MODEL, seed=self.seed, reference=self.voice_stamp)

    def close(self):
        if self.proc is not None:
            try:
                self.proc.stdin.close()
            except BrokenPipeError:
                pass
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            self.proc.stdout.close()
            self.proc = None
        if self.work is not None:
            self.work.cleanup()
            self.work = None

    def _start(self):
        self.work = tempfile.TemporaryDirectory(prefix="vagent-voice-")
        self.wav = Path(self.work.name) / "take.wav"
        worker = Path(__file__).with_name("personal_voice_worker.py")
        self.proc = subprocess.Popen([str(self.python), "-I", "-B", "-u", str(worker), str(self.root),
                                      MODEL, str(self.wav)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     text=True, encoding="utf-8")

    def synth(self, text, lang, voice, speed, instruct=None, *, seed=None):
        units = text_units(text, lang)
        if lang not in ("zh", "en") or not units or voice != VOICE or speed != 1.0 or instruct:
            raise ValueError("本人克隆音色只支持中英文原速讲解，请检查音色与文本")
        payload = dict(text=text, lang=lang, seed=self.seed if seed is None else seed,
                       limit=max(140, len(units) * (8 if lang == "zh" else 14) + 60))
        try:
            if self.proc is None:
                self._start()
            self.proc.stdin.write(json.dumps(payload) + "\n")
            self.proc.stdin.flush()
            with selectors.DefaultSelector() as ready:
                ready.register(self.proc.stdout, selectors.EVENT_READ)
                if not ready.select(timeout=max(180, len(units) * 6)):
                    raise TimeoutError("本人克隆语音合成超时")
            response = json.loads(self.proc.stdout.readline() or '{}')
            if not response.get("ok"):
                raise RuntimeError(response.get("error", "请检查 MLX 运行环境及 Metal 访问权限"))
            audio, sr = sf.read(self.wav, dtype="float32")
            if sr != SR or audio.ndim != 1 or len(audio) < SR // 10 or not np.isfinite(audio).all() or audio.std() < .001:
                raise ValueError("本地返回的音频无效")
        except (OSError, ValueError, RuntimeError) as exc:
            self.close()
            raise RuntimeError(f"本人克隆音色合成失败，已停止配音。{exc}") from exc
        timing = proportional_timings(text, lang, *speech_bounds(audio))
        return Speech(audio, timing, False, engine=PROVIDER, notes=[self.voice_stamp])
