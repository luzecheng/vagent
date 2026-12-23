"""The bilingual narrator used in the first Robot cooking episode."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading

import numpy as np
import soundfile as sf

from .base import SR, Speech, Unit, text_units

MODEL = "seed-tts-2.0"
VOICE = "zh_male_yuanboxiaoshu_uranus_bigtts"
SPEECH_RATE = -6
INSTRUCTIONS = {
    "zh": "用好奇、自然的科技纪录片口吻讲述，像和朋友聊天。开头带一点疑问，转折有期待，结尾温暖，避免播音腔。",
    "en": "Please speak in natural American English like a friendly science host. "
          "Sound curious and warm with conversational pacing.",
}
_quota_lock = threading.Lock()  # story.render can run both languages at once


def robot_default(config, folder, board, lang, mode):
    """Only Robot monologues use the remote narrator. Keep local previews and explicit casts."""
    if mode == "config":
        mode = (os.getenv("VAGENT_TTS_MODE") or os.getenv("VAGENT_ZH_TTS") or mode).strip().lower()
    if (mode not in ("config", "final") or not (folder / "robot2/beats.py").is_file()
            or board.get("cast") or any(s.get("speaker") for s in board["shots"])):
        return
    config["tts"][lang] = dict(provider="doubao", model=MODEL, voice=VOICE, speed=1 + SPEECH_RATE / 100,
                               instruct=INSTRUCTIONS[lang])
    if lang == "zh":
        config["tts"]["zh_mode"] = "final"


def _cli(*args):
    env = os.environ.copy()
    # Use the working Homebrew runtime for this CLI only, without touching global Node.
    node = Path("/opt/homebrew/opt/node@22/bin")
    if (node / "node").is_file():
        env["PATH"] = str(node) + os.pathsep + env.get("PATH", "")
    result = subprocess.run(["speech-cli", *args, "--project-name", "default"],
                            capture_output=True, text=True, timeout=110, env=env)
    if result.returncode:
        raise RuntimeError(f"speech-cli {args[0]} 失败，请检查登录、网络和额度。已停止配音。")
    return json.loads(result.stdout)


def _check_quota(text, instruction):
    resource = "volc.seedtts.default"
    info = _cli("saas", "resource-packs", "balances", "--resource-id", resource, "--timeout", "20s")
    remaining = sum(int(p["remaining_amount"]) for p in info.get("balances", [])
                    if p.get("resource_id") == resource and p.get("state") == "active"
                    and p.get("code", "").startswith("Free_API_Package_") and p.get("crop_type") == "text_words")
    # Conservative bound for multilingual text. Fail closed if the free pack cannot be confirmed.
    if info.get("status") != "ok" or remaining < len((text + instruction).encode("utf-8")):
        raise RuntimeError("无法确认豆包标准音色免费额度充足，已停止配音。")


def _timings(sentences, text, lang, duration):
    units = []
    for sentence in sentences:
        for w in sentence.get("words") or []:
            tokens = text_units(w["word"], lang)
            if not tokens:
                continue
            start, end = float(w["startTime"]), float(w["endTime"])
            if (len(tokens) != 1 or not 0 <= start < min(end, duration) or end > duration + .05
                    or (units and start < units[-1].start)):
                return []
            units.append(Unit(tokens[0], start, min(end, duration)))
    # Let the normal local aligner handle normalized numbers, split contractions, etc.
    return units if [u.text for u in units] == text_units(text, lang) else []


class DoubaoProvider:
    name = "doubao"

    def cache_identity(self):
        return {"provider": self.name, "model": MODEL, "sample_rate": SR}

    def synth(self, text, lang, voice, speed, instruct=None):
        if voice != VOICE:
            raise ValueError("豆包标准讲解只使用渊博小叔 2.0")
        instruction = instruct or INSTRUCTIONS[lang]
        with tempfile.TemporaryDirectory(prefix="vagent-speech-") as tmp:
            source, wav = Path(tmp) / "input.txt", Path(tmp) / "voice.wav"
            source.write_text(text, encoding="utf-8")
            with _quota_lock:
                _check_quota(text, instruction)
                response = _cli("tts", "--model", MODEL, "--speaker", voice, "--resource-id", MODEL,
                                "--text-file", str(source), "--speech-rate", str(round((speed - 1) * 100)),
                                "--instruction", instruction, "--format", "wav", "--sample-rate", str(SR),
                                "--subtitle", "--output", str(wav), "--timeout", "90s")
            if response.get("status") != "success" or not wav.is_file():
                raise RuntimeError("豆包未返回可用音频，已停止配音。")
            audio, rate = sf.read(wav, dtype="float32")
        if rate != SR or audio.ndim != 1 or not np.isfinite(audio).all() or not np.any(audio):
            raise ValueError("豆包配音需要有效的 24 kHz 单声道音频")
        units = _timings(response["result"].get("sentences", []), text, lang, len(audio) / SR)
        return Speech(audio, units, bool(units), engine=f"{self.name}:{MODEL}:{voice}")
