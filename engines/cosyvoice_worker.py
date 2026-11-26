"""CosyVoice worker, run with engines/cosyvoice/.venv/bin/python.

Reads one JSON request per line on stdin, writes one JSON reply per line on stdout:
  {"text": "...", "voice": "sft:中文男" | "cv2:<prompt name>", "speed": 1.0, "out": "/path.wav"}
  -> {"ok": true, "sample_rate": 24000, "seconds": 3.2} | {"ok": false, "error": "..."}

Voices
  sft:<speaker>     CosyVoice-300M-SFT built-in speaker (e.g. 中文男)
  cv2:<name>        CosyVoice2-0.5B zero-shot, prompt audio prompts/<name>.wav + prompts/<name>.txt
  cv2x:<name>       the same voice speaking another language than its prompt (cross-lingual: prompt text unused)
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import re
import sys
import time
import traceback

os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

ROOT = Path(__file__).resolve().parent / "cosyvoice"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "third_party/Matcha-TTS"))

import numpy as np  # noqa: E402
import torch  # noqa: E402
import torchaudio  # noqa: E402

_models = {}
# CPU by default: on Apple-silicon MPS this model produced corrupted audio (verified 2026-10-25:
# full-scale noise from CosyVoice2, garbled words from the SFT model). MPS stays opt-in for testing.
DEVICE = os.environ.get("VAGENT_COSYVOICE_DEVICE", "cpu")
DEFAULT_SEED = int(os.environ.get("VAGENT_COSYVOICE_SEED", "42"))


def _seed_all(seed: int) -> None:
    """Fix all RNG states before each synthesis so voice timbre/prosody stay consistent."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    if hasattr(torch, "mps") and hasattr(torch.mps, "manual_seed"):
        try:
            torch.mps.manual_seed(seed)
        except Exception:
            pass


def _log(message: str) -> None:
    print(f"[cosyvoice-worker] {message}", file=sys.stderr, flush=True)


def _failure(phase: str, exc: Exception) -> dict:
    _log(f"phase={phase} failed: {type(exc).__name__}: {exc}")
    traceback.print_exc(file=sys.stderr)
    return {"ok": False, "phase": phase, "error": f"{type(exc).__name__}: {exc}"}


def _to_device(engine):
    """CosyVoice only chooses CUDA or CPU; move it onto Apple's GPU when available."""
    if DEVICE == "cpu":
        return engine
    device = torch.device(DEVICE)
    for part in ("llm", "flow", "hift"):
        getattr(engine.model, part).to(device)
    engine.model.device = device
    engine.frontend.device = device
    return engine


def model(kind: str):
    if kind not in _models:
        started = time.monotonic()
        _log(f"phase=initialization start kind={kind} device={DEVICE}")
        if kind == "sft":
            from cosyvoice.cli.cosyvoice import CosyVoice

            _models[kind] = _to_device(CosyVoice(str(ROOT / "pretrained_models/CosyVoice-300M-SFT"), load_jit=False,
                                                 fp16=False))
        else:
            from cosyvoice.cli.cosyvoice import CosyVoice2

            _models[kind] = _to_device(CosyVoice2(str(ROOT / "pretrained_models/CosyVoice2-0.5B"), load_jit=False,
                                                  load_trt=False, fp16=False))
        _log(f"phase=initialization complete kind={kind} elapsed_s={time.monotonic() - started:.1f}")
    return _models[kind]


def synth(request: dict) -> dict:
    kind, _, name = request["voice"].partition(":")
    model_kind = "sft" if kind == "sft" else "cv2"
    try:
        engine = model(model_kind)   # cv2 and cv2x share one loaded model
    except Exception as exc:
        return _failure("initialization", exc)
    speed = float(request.get("speed", 1.0))
    instruct = request.get("instruct", "")
    text = request.get("text", "")
    raw_seed = request.get("seed", DEFAULT_SEED)
    seed = int(raw_seed) if raw_seed is not None else None

    # Parse inline [instruct: ...] or [emotion: ...] tag if present
    m = re.match(r"^\s*\[(?:instruct|emotion):\s*([^\]]+)\]\s*(.*)$", text, re.DOTALL)
    if m:
        instruct = instruct or m.group(1).strip()
        text = m.group(2).strip()

    if not text.strip():
        _log("phase=synthesis empty text, emitting silence")
        silent_audio = torch.zeros((1, int(0.1 * engine.sample_rate)), dtype=torch.float32)
        torchaudio.save(request["out"], silent_audio, engine.sample_rate)
        return {"ok": True, "sample_rate": engine.sample_rate, "seconds": 0.1, "phase": "synthesis"}

    if seed is not None:
        _seed_all(seed)

    try:
        if kind == "sft":
            if instruct:
                _log(f"phase=synthesis start voice={request['voice']} seed={seed} mode=instruct instruct={instruct}")
                chunks = engine.inference_instruct(text, name, instruct, stream=False, speed=speed)
            else:
                _log(f"phase=synthesis start voice={request['voice']} seed={seed}")
                chunks = engine.inference_sft(text, name, stream=False, speed=speed)
        else:
            prompt_dir = Path(__file__).resolve().parent / "prompts"
            prompt_wav = prompt_dir / f"{name}.wav"
            if not prompt_wav.exists():
                raise FileNotFoundError(f"voice prompt not found: {prompt_wav}")
            if kind == "cv2x":
                _log(f"phase=synthesis start voice={request['voice']} seed={seed} prompt={prompt_wav}")
                chunks = engine.inference_cross_lingual(text, str(prompt_wav), stream=False, speed=speed)
            elif instruct:
                if "<|endofprompt|>" not in instruct:
                    if not instruct.startswith("You are a helpful assistant"):
                        instruct = f"You are a helpful assistant. {instruct}"
                    instruct = f"{instruct.strip()}<|endofprompt|>"
                _log(f"phase=synthesis start voice={request['voice']} seed={seed} prompt={prompt_wav} mode=instruct2 instruct={instruct}")
                chunks = engine.inference_instruct2(text, instruct, str(prompt_wav), stream=False, speed=speed)
            else:
                prompt_text_path = prompt_dir / f"{name}.txt"
                if not prompt_text_path.exists():
                    raise FileNotFoundError(f"voice prompt text not found: {prompt_text_path}")
                prompt_text = prompt_text_path.read_text(encoding="utf-8").strip()
                _log(f"phase=synthesis start voice={request['voice']} seed={seed} prompt={prompt_wav}")
                chunks = engine.inference_zero_shot(text, prompt_text, str(prompt_wav), stream=False, speed=speed)
        chunks = list(chunks)
        if not chunks:
            _log("phase=synthesis no chunks returned, emitting silence")
            audio = torch.zeros((1, int(0.1 * engine.sample_rate)), dtype=torch.float32)
        else:
            audio = torch.cat([chunk["tts_speech"] for chunk in chunks], dim=1)
        torchaudio.save(request["out"], audio, engine.sample_rate)
        seconds = audio.shape[1] / engine.sample_rate
        _log(f"phase=synthesis complete voice={request['voice']} seconds={seconds:.2f}")
        return {"ok": True, "sample_rate": engine.sample_rate, "seconds": seconds, "phase": "synthesis"}
    except Exception as exc:
        return _failure("synthesis", exc)


def main() -> None:
    torch.set_num_threads(4)
    replies = sys.stdout
    sys.stdout = sys.stderr  # libraries print progress to stdout; keep that channel for JSON replies only
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = synth(json.loads(line))
        except Exception as exc:  # report to the parent, keep serving
            reply = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        replies.write(json.dumps(reply, ensure_ascii=False) + "\n")
        replies.flush()


if __name__ == "__main__":
    main()
