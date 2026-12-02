"""Layered configuration: config/default.yaml <- brand.yaml <- config/local.yaml <- command-line overrides.

config/local.yaml is git-ignored: per-machine choices (e.g. the CosyVoice voice) that should not be published."""
from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

import yaml

PROJECT = Path(__file__).resolve().parents[2]
DEFAULT_ZH_FAST = {"provider": "kokoro", "model": "v1.1-zh", "voice": "zm_010", "speed": 1.05}
DEFAULT_ZH_COSYVOICE = {"provider": "cosyvoice", "model": "cosyvoice2", "voice": "cv2:me", "speed": 1.05, "seed": 42}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _brand_overrides(brand: dict) -> dict:
    """brand.yaml uses a few friendly top-level keys; map them onto config paths."""
    mapped: dict[str, Any] = {"brand": brand}
    voices = brand.get("voices") or {}
    if voices:
        mapped["tts"] = {lang: {"voice": voice} for lang, voice in voices.items()}
    if brand.get("duration"):
        mapped["duration"] = brand["duration"]
    return mapped


def apply_tts_mode(config: dict, mode: str | None = None) -> dict:
    """Resolve Chinese TTS channel: 'config' (default), 'fast'/'draft'/'kokoro', or 'final'/'cosyvoice'."""
    tts = config.setdefault("tts", {})
    raw_mode = (mode or "").strip().lower()
    if not raw_mode or raw_mode == "config":
        raw_mode = (os.environ.get("VAGENT_TTS_MODE") or os.environ.get("VAGENT_ZH_TTS") or "config").strip().lower()
    if raw_mode not in {"config", "fast", "draft", "kokoro", "final", "cosyvoice"}:
        raise ValueError(f"unknown TTS mode: {raw_mode!r} (expected config|fast|final|kokoro|cosyvoice)")

    if "zh_final" not in tts and isinstance(tts.get("zh"), dict):
        tts["zh_final"] = copy.deepcopy(tts["zh"])

    if raw_mode in {"fast", "draft", "kokoro"}:
        fast_spec = copy.deepcopy(tts.get("zh_fast") or DEFAULT_ZH_FAST)
        if raw_mode == "kokoro" and fast_spec.get("provider") != "kokoro":
            fast_spec = copy.deepcopy(DEFAULT_ZH_FAST)
        tts["zh"] = fast_spec
        tts["zh_mode"] = "fast"
    elif raw_mode in {"final", "cosyvoice"}:
        final_spec = copy.deepcopy(tts.get("zh_final") or tts.get("zh") or DEFAULT_ZH_COSYVOICE)
        if raw_mode == "cosyvoice" and final_spec.get("provider") != "cosyvoice":
            final_spec = copy.deepcopy(DEFAULT_ZH_COSYVOICE)
        tts["zh"] = final_spec
        tts["zh_mode"] = "final"
    else:
        provider = (tts.get("zh") or {}).get("provider", "")
        tts["zh_mode"] = "fast" if provider == "kokoro" else "final"
    return config


def load(overrides: dict | None = None, brand_path: Path | None = None, local_path: Path | None = None,
         *, tts_mode: str | None = None) -> dict:
    config = yaml.safe_load((PROJECT / "config/default.yaml").read_text(encoding="utf-8"))
    brand_file = brand_path or PROJECT / "brand.yaml"
    if brand_file.exists():
        config = _merge(config, _brand_overrides(yaml.safe_load(brand_file.read_text(encoding="utf-8")) or {}))
    local_file = local_path or PROJECT / "config/local.yaml"
    if local_file.exists():
        config = _merge(config, yaml.safe_load(local_file.read_text(encoding="utf-8")) or {})
    config = _merge(config, overrides or {})
    explicit_mode = tts_mode or (overrides or {}).get("tts_mode")
    apply_tts_mode(config, mode=explicit_mode)
    for key, value in config["paths"].items():
        path = Path(value)
        config["paths"][key] = str(path if path.is_absolute() else PROJECT / path)
    return config


def music(config: dict | None = None) -> bool:
    """Whether to lay background music under the voice-over (config audio.music; off unless set)."""
    return bool(((config if config is not None else load()).get("audio") or {}).get("music", False))
