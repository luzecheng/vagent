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

import hashlib
import json
import os
from pathlib import Path
import random
import re
import sys
import time
import traceback

os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

# Avoid 2-5s ModelScope HTTPS 403 stall on cold start when wetext is not cached locally.
if os.environ.get("VAGENT_COSYVOICE_ALLOW_WETEXT_DOWNLOAD", "0") != "1":
    _wetext_local = Path.home() / ".cache/modelscope/hub/pengzhendong/wetext"
    if not _wetext_local.exists():
        sys.modules.setdefault("wetext", None)

ROOT = Path(__file__).resolve().parent / "cosyvoice"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "third_party/Matcha-TTS"))

import numpy as np  # noqa: E402
import torch  # noqa: E402
import torchaudio  # noqa: E402

_models = {}
_prompt_acoustic_cache: dict[tuple[str, str, int, int], dict] = {}
# CPU by default: empirically verified on Apple M1 (8GB, PyTorch 2.3.1, 2026-12-02):
#   - `llm` on MPS fp32/fp16 is 1.8x-2.5x SLOWER than 4-thread CPU due to single-token launch overhead.
#   - `flow` on MPS outputs full-scale clipping noise (rms=0.95 vs clean CPU rms=0.045).
#   - 4 P-core CPU threads + cached prompt acoustic features is the fastest clean path on Apple M1.
DEVICE = os.environ.get("VAGENT_COSYVOICE_DEVICE", "cpu")
DEFAULT_SEED = int(os.environ.get("VAGENT_COSYVOICE_SEED", "42"))
NUM_THREADS = int(os.environ.get("VAGENT_COSYVOICE_THREADS", "4"))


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


def _cached_prompt_acoustic(engine, model_kind: str, prompt_wav: Path) -> tuple[dict, bool]:
    """Extract and cache speaker acoustic tensors (speech_feat, speech_token, embedding) per prompt file."""
    resolved = prompt_wav.resolve()
    st = resolved.stat()
    cache_key = (model_kind, str(resolved), st.st_mtime_ns, st.st_size)
    cached = _prompt_acoustic_cache.get(cache_key)
    if cached is not None:
        return cached, True
    t0 = time.monotonic()
    fe = engine.frontend
    speech_feat, speech_feat_len = fe._extract_speech_feat(str(resolved))
    speech_token, speech_token_len = fe._extract_speech_token(str(resolved))
    if engine.sample_rate == 24000:
        # CosyVoice2 requires speech_feat length == 2 * speech_token length
        token_len = min(int(speech_feat.shape[1] / 2), speech_token.shape[1])
        speech_feat = speech_feat[:, :2 * token_len]
        speech_feat_len = torch.tensor([2 * token_len], dtype=torch.int32, device=fe.device)
        speech_token = speech_token[:, :token_len]
        speech_token_len = torch.tensor([token_len], dtype=torch.int32, device=fe.device)
    embedding = fe._extract_spk_embedding(str(resolved))
    acoustic = {
        "llm_prompt_speech_token": speech_token,
        "llm_prompt_speech_token_len": speech_token_len,
        "flow_prompt_speech_token": speech_token,
        "flow_prompt_speech_token_len": speech_token_len,
        "prompt_speech_feat": speech_feat,
        "prompt_speech_feat_len": speech_feat_len,
        "llm_embedding": embedding,
        "flow_embedding": embedding,
    }
    _prompt_acoustic_cache[cache_key] = acoustic
    _log(f"phase=prompt_extract complete prompt={resolved.name} elapsed_s={time.monotonic() - t0:.2f}")
    return acoustic, False


def _prepare_spk_cache(engine, model_kind: str, prompt_wav: Path, prompt_text: str) -> tuple[str, bool]:
    """Register a cached speaker entry in frontend.spk2info reusing acoustic tensors with fresh prompt_text tokens."""
    acoustic, hit = _cached_prompt_acoustic(engine, model_kind, prompt_wav)
    resolved = prompt_wav.resolve()
    st = resolved.stat()
    text_hash = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()[:16]
    spk_id = f"__vagent_cache__:{model_kind}:{resolved.name}:{st.st_mtime_ns}:{text_hash}"
    if spk_id not in engine.frontend.spk2info:
        prompt_text_token, prompt_text_token_len = engine.frontend._extract_text_token(prompt_text)
        engine.frontend.spk2info[spk_id] = {
            "prompt_text": prompt_text_token,
            "prompt_text_len": prompt_text_token_len,
            **acoustic,
        }
    return spk_id, hit


def _handle_control(request: dict) -> dict | None:
    action = request.get("action")
    if action == "ping":
        return {
            "ok": True,
            "action": "ping",
            "pid": os.getpid(),
            "device": DEVICE,
            "threads": torch.get_num_threads(),
            "loaded_models": sorted(_models.keys()),
            "cached_prompts": len(_prompt_acoustic_cache),
        }
    if action == "warmup":
        voice = str(request.get("voice") or "cv2:me")
        kind, _, name = voice.partition(":")
        model_kind = "sft" if kind == "sft" else "cv2"
        started = time.monotonic()
        try:
            engine = model(model_kind)
            prompt_hit = None
            if model_kind != "sft" and name:
                prompt_wav = Path(__file__).resolve().parent / "prompts" / f"{name}.wav"
                if prompt_wav.exists():
                    _, prompt_hit = _cached_prompt_acoustic(engine, model_kind, prompt_wav)
            return {
                "ok": True,
                "action": "warmup",
                "pid": os.getpid(),
                "device": DEVICE,
                "threads": torch.get_num_threads(),
                "loaded_models": sorted(_models.keys()),
                "cached_prompts": len(_prompt_acoustic_cache),
                "prompt_cache_hit": prompt_hit,
                "elapsed_s": round(time.monotonic() - started, 2),
            }
        except Exception as exc:
            return _failure("warmup", exc)
    return None


def synth(request: dict) -> dict:
    ctrl = _handle_control(request)
    if ctrl is not None:
        return ctrl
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

    synth_started = time.monotonic()
    prompt_cache_hit: bool | None = None
    try:
        with torch.inference_mode():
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
                    spk_id, prompt_cache_hit = _prepare_spk_cache(engine, model_kind, prompt_wav, "")
                    _log(
                        f"phase=synthesis start voice={request['voice']} seed={seed} "
                        f"prompt={prompt_wav} prompt_cache={'hit' if prompt_cache_hit else 'miss'}"
                    )
                    chunks = engine.inference_cross_lingual(
                        text, str(prompt_wav), zero_shot_spk_id=spk_id, stream=False, speed=speed
                    )
                elif instruct:
                    if "<|endofprompt|>" not in instruct:
                        if not instruct.startswith("You are a helpful assistant"):
                            instruct = f"You are a helpful assistant. {instruct}"
                        instruct = f"{instruct.strip()}<|endofprompt|>"
                    spk_id, prompt_cache_hit = _prepare_spk_cache(engine, model_kind, prompt_wav, instruct)
                    _log(
                        f"phase=synthesis start voice={request['voice']} seed={seed} prompt={prompt_wav} "
                        f"mode=instruct2 prompt_cache={'hit' if prompt_cache_hit else 'miss'} instruct={instruct}"
                    )
                    chunks = engine.inference_instruct2(
                        text, instruct, str(prompt_wav), zero_shot_spk_id=spk_id, stream=False, speed=speed
                    )
                else:
                    prompt_text_path = prompt_dir / f"{name}.txt"
                    if not prompt_text_path.exists():
                        raise FileNotFoundError(f"voice prompt text not found: {prompt_text_path}")
                    prompt_text = prompt_text_path.read_text(encoding="utf-8").strip()
                    prompt_text_norm = engine.frontend.text_normalize(prompt_text, split=False, text_frontend=True)
                    spk_id, prompt_cache_hit = _prepare_spk_cache(engine, model_kind, prompt_wav, prompt_text_norm)
                    _log(
                        f"phase=synthesis start voice={request['voice']} seed={seed} "
                        f"prompt={prompt_wav} prompt_cache={'hit' if prompt_cache_hit else 'miss'}"
                    )
                    chunks = engine.inference_zero_shot(
                        text, prompt_text, str(prompt_wav), zero_shot_spk_id=spk_id, stream=False, speed=speed
                    )
            chunks = list(chunks)
        if not chunks:
            _log("phase=synthesis no chunks returned, emitting silence")
            audio = torch.zeros((1, int(0.1 * engine.sample_rate)), dtype=torch.float32)
        else:
            audio = torch.cat([chunk["tts_speech"] for chunk in chunks], dim=1)
        torchaudio.save(request["out"], audio, engine.sample_rate)
        seconds = audio.shape[1] / engine.sample_rate
        elapsed = time.monotonic() - synth_started
        _log(
            f"phase=synthesis complete voice={request['voice']} seconds={seconds:.2f} "
            f"elapsed_s={elapsed:.2f} prompt_cache={prompt_cache_hit}"
        )
        return {
            "ok": True,
            "sample_rate": engine.sample_rate,
            "seconds": seconds,
            "elapsed_s": round(elapsed, 2),
            "prompt_cache_hit": prompt_cache_hit,
            "phase": "synthesis",
        }
    except Exception as exc:
        return _failure("synthesis", exc)


def main() -> None:
    torch.set_num_threads(NUM_THREADS)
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
