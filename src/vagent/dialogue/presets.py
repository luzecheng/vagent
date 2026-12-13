"""Voice and visual identity presets for two-character dialogue stories (default: Mom & Son)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from vagent.config import PROJECT

PROMPTS_DIR = PROJECT / "engines" / "prompts"


def _has_prompt(name: str) -> bool:
    return (PROMPTS_DIR / f"{name}.wav").exists() and (PROMPTS_DIR / f"{name}.txt").exists()


def _mom_son_cast(*, tts_mode: str = "auto") -> dict[str, dict[str, Any]]:
    """Build Mom & Son dual-voice cast config.

    - Chinese Mom default (`auto` / `final` / `cosyvoice`): CosyVoice2-0.5B zero-shot (`cv2:mom`)
      with warm storytelling instruction (`请用温柔耐心、给孩子讲故事的妈妈语调表达`, 0.98x, seed=42)
      when `engines/prompts/mom.wav` exists; falls back to Kokoro `v1.1-zh` `zf_008` for `--tts kokoro`/`fast`.
    - Chinese Son default: Kokoro `v1.1-zh` `zf_001` (+2.2 semitones, bright lively young boy),
      auto-upgrading to CosyVoice2 (`cv2:son`) when `engines/prompts/son.wav` exists.
    - English default: Kokoro v1.0 `af_heart` (warm maternal female, 0.94x) + `am_liam` (clear, unhurried young male, 0.88x, 0.0st).
    """
    use_cv_mom = tts_mode in {"auto", "final", "cosyvoice"} and _has_prompt("mom")
    use_cv_son = tts_mode in {"auto", "final", "cosyvoice"} and _has_prompt("son")

    mom_zh: dict[str, Any] = (
        {
            "provider": "cosyvoice",
            "model": "cosyvoice2",
            "voice": "cv2:mom",
            "speed": 0.98,
            "seed": 42,
            "instruct": "请用温柔耐心、给孩子讲故事的妈妈语调表达",
            "pitch_semitones": 0.0,
        }
        if use_cv_mom
        else {
            "provider": "kokoro",
            "model": "v1.1-zh",
            "voice": "zf_008",
            "speed": 0.98,
            "pitch_semitones": 0.0,
        }
    )

    son_zh: dict[str, Any] = (
        {
            "provider": "cosyvoice",
            "model": "cosyvoice2",
            "voice": "cv2:son",
            "speed": 1.05,
            "seed": 42,
            "instruct": "请用天真好奇、活泼清脆的小男孩语调表达",
            "pitch_semitones": 0.0,
        }
        if use_cv_son
        else {
            "provider": "kokoro",
            "model": "v1.1-zh",
            "voice": "zf_001",
            "speed": 1.06,
            "pitch_semitones": 2.2,
        }
    )

    return {
        "mom": {
            "label": "妈妈",
            "label_en": "Mom",
            "role": "mother",
            "side": "left",
            "color": "#FFD166",
            "bg_color": "#2A2110",
            "aliases": ["妈妈", "妈", "母亲", "麻麻", "mom", "mother", "mama"],
            "tts": {
                "zh": mom_zh,
                "en": {
                    "provider": "kokoro",
                    "model": "v1.0",
                    "voice": "af_heart",
                    "speed": 0.94,
                    "pitch_semitones": 0.0,
                },
            },
        },
        "son": {
            "label": "儿子",
            "label_en": "Son",
            "role": "child_boy",
            "side": "right",
            "color": "#38BDF8",
            "bg_color": "#0D2438",
            "aliases": ["儿子", "宝宝", "孩子", "小朋友", "男孩", "小明", "小宝", "son", "boy", "kid", "child"],
            "tts": {
                "zh": son_zh,
                "en": {
                    "provider": "kokoro",
                    "model": "v1.0",
                    "voice": "am_liam",
                    "speed": 0.88,
                    "pitch_semitones": 0.0,
                },
            },
        },
    }


def _host_guest_cast(*, tts_mode: str = "auto") -> dict[str, dict[str, Any]]:
    return {
        "host": {
            "label": "甲",
            "label_en": "Host",
            "role": "host",
            "side": "left",
            "color": "#FFD166",
            "bg_color": "#2A2110",
            "aliases": ["甲", "主持人", "问", "a", "host"],
            "tts": {
                "zh": {"provider": "kokoro", "model": "v1.1-zh", "voice": "zm_010", "speed": 1.03, "pitch_semitones": 0.0},
                "en": {"provider": "kokoro", "model": "v1.0", "voice": "am_michael", "speed": 1.0, "pitch_semitones": 0.0},
            },
        },
        "guest": {
            "label": "乙",
            "label_en": "Guest",
            "role": "guest",
            "side": "right",
            "color": "#34E8B8",
            "bg_color": "#0A2622",
            "aliases": ["乙", "嘉宾", "答", "b", "guest"],
            "tts": {
                "zh": {"provider": "kokoro", "model": "v1.1-zh", "voice": "zf_008", "speed": 1.0, "pitch_semitones": 0.0},
                "en": {"provider": "kokoro", "model": "v1.0", "voice": "af_heart", "speed": 1.0, "pitch_semitones": 0.0},
            },
        },
    }


CAST_PRESETS = {
    "mom_son": _mom_son_cast,
    "host_guest": _host_guest_cast,
}


def build_cast(preset: str = "mom_son", *, tts_mode: str = "auto") -> dict[str, dict[str, Any]]:
    fn = CAST_PRESETS.get(preset, _mom_son_cast)
    return fn(tts_mode=tts_mode)


def resolve_speaker_id(raw_name: str, cast: dict[str, dict[str, Any]]) -> str:
    """Map a script speaker label (e.g. '妈妈', '儿子', 'Mom', 'Son') to a canonical cast ID."""
    clean = raw_name.strip().strip("（）()[]【】").lower()
    if not clean:
        return next(iter(cast.keys()), "mom")
    for spk_id, info in cast.items():
        if clean == spk_id.lower() or clean == str(info.get("label", "")).lower() or clean == str(info.get("label_en", "")).lower():
            return spk_id
        for alias in info.get("aliases") or []:
            if clean == str(alias).lower():
                return spk_id
    # Fallback: match by first appearance order when custom names are used
    return clean
