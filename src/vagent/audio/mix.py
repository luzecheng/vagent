"""Final audio: voice normalised to about -16 LUFS, optional ducked music well below it, fades, limiter."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

import numpy as np
import os
import soundfile as sf

from .music import SR, compose, duck_gain

VOICE_LUFS = float(os.environ.get("VAGENT_VOICE_LUFS", "-16.0"))
MUSIC_BELOW_VOICE_LU = 16.0  # velvety midnight ambient bed well below spoken voice before ducking


def _loudness(path: Path) -> dict:
    text = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null",
                           "-"], capture_output=True, text=True).stderr
    return json.loads(text[text.rfind("{"):text.rfind("}") + 1])


def _integrated(path: Path) -> float:
    text = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-filter_complex", "ebur128=peak=true", "-f", "null",
                           "-"], capture_output=True, text=True).stderr
    summary = text[text.rfind("Summary:"):]
    return float(re.search(r"I:\s+(-?[\d.]+)", summary).group(1))


def normalise_voice(voice_wav: Path, out: Path) -> Path:
    m = _loudness(voice_wav)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice_wav), "-af",
                    f"loudnorm=I={VOICE_LUFS}:TP=-2:LRA=11:linear=true:measured_I={m['input_i']}:"
                    f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
                    f"offset={m['target_offset']}", "-ar", str(SR), "-ac", "1", str(out)], check=True)
    return out


def _music_bed(voice: np.ndarray, duration: float, seed: int, work: Path) -> np.ndarray:
    n = len(voice)
    music = compose(duration, seed)[:n]
    music_path = work / "music_raw.wav"
    sf.write(music_path, music, SR)
    gain = 10 ** ((VOICE_LUFS - MUSIC_BELOW_VOICE_LU - _integrated(music_path)) / 20)
    music = music * gain * duck_gain(voice, n)[:, None]
    fade_in, fade_out = int(1.5 * SR), int(2.5 * SR)
    music[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    music[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
    return music


def _sfx_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "robotfilm" / "sfx"


SFX_VOICE_DUCK_DB = 3.0  # gently attenuate Micro-SFX by 3 dB when overlapping active spoken syllables


def _render_sfx_bed(
    sfx_events: list[tuple[float, str, float]],
    n_samples: int,
    work: Path,
    voice: np.ndarray | None = None,
    duck_db: float = SFX_VOICE_DUCK_DB,
) -> np.ndarray:
    """Render deterministic stereo tactile Micro-SFX cues onto a 48kHz buffer with optional voice-aware ducking."""
    bed = np.zeros((n_samples, 2), dtype=np.float32)
    sfx_root = _sfx_dir()
    cache_dir = work / "sfx_pcm"
    cache_dir.mkdir(parents=True, exist_ok=True)
    decoded: dict[str, np.ndarray] = {}

    for ev in sfx_events:
        if len(ev) < 2:
            continue
        t_sec = float(ev[0])
        name = str(ev[1]).strip()
        gain = float(ev[2]) if len(ev) >= 3 else 0.20
        if t_sec < 0.0 or gain <= 0.0:
            continue
        if name not in decoded:
            src = Path(name)
            if not src.is_file():
                for ext in ("", ".mp3", ".wav"):
                    cand = sfx_root / f"{name}{ext}"
                    if cand.is_file():
                        src = cand
                        break
            if not src.is_file():
                continue
            wav_out = cache_dir / f"{src.stem}.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ar", str(SR), "-ac", "2", str(wav_out)],
                check=True,
            )
            arr, _ = sf.read(wav_out, dtype="float32")
            if arr.ndim == 1:
                arr = arr[:, None].repeat(2, axis=1)
            # Peak-normalize each SFX clip to -1 dBFS (0.89) so quiet clips like chime/click
            # have consistent, clearly audible tactile presence when scaled by `gain`.
            peak = float(np.max(np.abs(arr))) if len(arr) else 0.0
            if peak > 1e-5:
                arr = arr * np.float32(0.89 / peak)
            decoded[name] = arr
        clip = decoded[name]
        start_idx = int(round(t_sec * SR))
        if start_idx >= n_samples:
            continue
        end_idx = min(n_samples, start_idx + len(clip))
        bed[start_idx:end_idx] += clip[: end_idx - start_idx] * np.float32(gain)
    if voice is not None and float(duck_db) > 0.0 and n_samples > 0:
        env = duck_gain(voice, n_samples, depth_db=float(duck_db)).astype(np.float32)
        bed = bed * env[:, None]
    return bed


def mix(
    voice_wav: Path,
    duration: float,
    seed: int,
    work: Path,
    music: bool = True,
    sfx_events: list[tuple[float, str, float]] | None = None,
) -> tuple[Path, dict]:
    """Return (final_mix.wav, stats).  The final file is measured and corrected to VOICE_LUFS.

    music=False gives a voice-only track (config `audio.music`).
    sfx_events accepts optional ``[(time_s, sfx_name, gain), ...]`` tactile cues.
    """
    work.mkdir(parents=True, exist_ok=True)
    voice_path = normalise_voice(voice_wav, work / "voice_norm.wav")
    voice, _ = sf.read(voice_path, dtype="float32")
    n = int(duration * SR)
    voice = np.pad(voice, (0, max(0, n - len(voice))))[:n]
    # mono voice into stereo at -3 dB per channel keeps its loudness unchanged (R128 sums channel energy)
    premix = (voice * np.float32(1 / np.sqrt(2)))[:, None].repeat(2, axis=1)
    bed = _music_bed(voice, duration, seed, work) if music else None
    if bed is not None:
        premix = premix + bed
    sfx_count = 0
    if sfx_events:
        sfx_bed = _render_sfx_bed(sfx_events, n, work, voice=voice)
        premix = premix + sfx_bed
        sfx_count = len(sfx_events)
    pre_path = work / "premix.wav"
    sf.write(pre_path, premix.astype(np.float32), SR)
    correction = VOICE_LUFS - _integrated(pre_path)
    out = work / "final_mix.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(pre_path), "-af",
                    f"volume={correction:.2f}dB,alimiter=limit=0.84:level=false:attack=5:release=50",
                    "-ar", str(SR), str(out)], check=True)
    music_lufs = None
    if bed is not None:
        sf.write(work / "music.wav", bed.astype(np.float32), SR)
        music_lufs = round(_integrated(work / "music.wav") + correction, 1)
    stats = {"target_lufs": VOICE_LUFS, "final_lufs": _integrated(out), "music_lufs": music_lufs,
             "sfx_count": sfx_count, "correction_db": round(correction, 2), "peak_dbtp": _true_peak(out)}
    return out, stats


def _true_peak(path: Path) -> float:
    text = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-filter_complex", "ebur128=peak=true", "-f", "null",
                           "-"], capture_output=True, text=True).stderr
    summary = text[text.rfind("Summary:"):]
    return float(re.search(r"Peak:\s+(-?[\d.]+)", summary).group(1))
