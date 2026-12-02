"""Final audio: voice normalised to about -16 LUFS, optional ducked music well below it, fades, limiter."""
from __future__ import annotations

import hashlib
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
SFX_MIN_GAP_S = 0.42     # sparse tactile cadence: merge overlapping bursts inside 0.42s windows
_SFX_PRIORITY = {
    "impact-bass-1": 5,
    "chime": 4,
    "whoosh-short": 3,
    "pop": 2,
    "click": 1,
}


def dedupe_sfx_events(
    sfx_events: list[tuple[float, str, float]],
    *,
    min_gap_s: float = SFX_MIN_GAP_S,
) -> list[tuple[float, str, float]]:
    """Collapse tightly clustered SFX events, keeping the highest-priority / loudest cue per window."""
    cleaned: list[tuple[float, str, float]] = []
    for ev in sfx_events:
        if len(ev) < 2:
            continue
        t_sec = float(ev[0])
        name = str(ev[1]).strip()
        gain = float(ev[2]) if len(ev) >= 3 else 0.20
        if t_sec >= 0.0 and gain > 0.0 and name:
            cleaned.append((t_sec, name, gain))
    cleaned.sort(key=lambda item: item[0])
    if min_gap_s <= 0.0 or len(cleaned) <= 1:
        return cleaned

    kept: list[tuple[float, str, float]] = []
    for ev in cleaned:
        if not kept or (ev[0] - kept[-1][0]) >= min_gap_s:
            kept.append(ev)
        else:
            prev = kept[-1]
            p_new = (_SFX_PRIORITY.get(ev[1], 1), ev[2])
            p_old = (_SFX_PRIORITY.get(prev[1], 1), prev[2])
            if p_new > p_old:
                kept[-1] = ev
    return kept


def compute_sfx_semitones(
    sfx_events: list[tuple[float, str, float]],
    *,
    seed: int = 19,
) -> list[float]:
    """Deterministic per-cue micro pitch offsets (in semitones) with adjacent same-cue anti-repeat."""
    last_by_name: dict[str, float] = {}
    offsets: list[float] = []
    for idx, (t_sec, name, _gain) in enumerate(sfx_events):
        is_tonal = name in {"chime", "impact-bass-1"}
        max_st = 0.75 if is_tonal else 1.85
        min_sep = 0.55 if is_tonal else 1.10
        digest = hashlib.sha256(f"{seed}:{idx}:{name}:{t_sec:.2f}".encode("utf-8")).digest()
        u = int.from_bytes(digest[:4], "big") / float(0xFFFFFFFF)  # [0, 1]
        st = (u * 2.0 - 1.0) * max_st
        prev = last_by_name.get(name)
        if prev is not None and abs(st - prev) < min_sep:
            cand_up = prev + min_sep
            cand_dn = prev - min_sep
            if cand_up <= max_st and (cand_dn < -max_st or abs(cand_up - st) <= abs(cand_dn - st)):
                st = cand_up
            elif cand_dn >= -max_st:
                st = cand_dn
            else:
                st = -prev
        st = round(max(-max_st, min(max_st, st)), 3)
        last_by_name[name] = st
        offsets.append(st)
    return offsets


def _pitch_shift_stereo(arr: np.ndarray, semitones: float) -> np.ndarray:
    """Fast deterministic resample pitch shift for short tactile SFX clips."""
    if abs(semitones) < 1e-3 or len(arr) < 8:
        return arr
    ratio = float(2.0 ** (semitones / 12.0))
    new_len = max(8, int(round(len(arr) / ratio)))
    src_x = np.linspace(0.0, len(arr) - 1, new_len, dtype=np.float64)
    idx0 = np.floor(src_x).astype(np.int64)
    idx1 = np.minimum(idx0 + 1, len(arr) - 1)
    frac = (src_x - idx0).astype(np.float32)[:, None]
    return (arr[idx0] * (1.0 - frac) + arr[idx1] * frac).astype(np.float32)


def _soft_lowpass_stereo(arr: np.ndarray, cutoff_hz: float, sr: int = SR) -> np.ndarray:
    """Gentle 1-pole low-pass + 3ms micro-fades so tactile SFX sit warmly beneath speech sibilance."""
    if len(arr) < 4:
        return arr
    out = arr.astype(np.float32, copy=True)
    if cutoff_hz > 0.0 and cutoff_hz < sr * 0.45:
        rc = 1.0 / (2.0 * np.pi * float(cutoff_hz))
        dt = 1.0 / float(sr)
        alpha = np.float32(dt / (rc + dt))
        y = out[0].copy()
        for k in range(1, len(out)):
            y = y + alpha * (out[k] - y)
            out[k] = y
    fade = min(len(out) // 4, max(1, int(0.003 * sr)))
    if fade > 1:
        ramp_in = np.linspace(0.0, 1.0, fade, dtype=np.float32)[:, None]
        out[:fade] *= ramp_in
        out[-fade:] *= ramp_in[::-1]
    return out


def _render_sfx_bed(
    sfx_events: list[tuple[float, str, float]],
    n_samples: int,
    work: Path,
    voice: np.ndarray | None = None,
    duck_db: float = SFX_VOICE_DUCK_DB,
    *,
    seed: int = 19,
    min_gap_s: float = SFX_MIN_GAP_S,
    enhance_sfx: bool = True,
) -> tuple[np.ndarray, int]:
    """Render deterministic stereo tactile Micro-SFX cues onto a 48kHz buffer.

    Applies sparse collector deduplication, deterministic per-cue pitch variety with
    adjacent anti-repeat, warm low-pass softening, and optional voice-aware ducking.
    """
    bed = np.zeros((n_samples, 2), dtype=np.float32)
    sfx_root = _sfx_dir()
    cache_dir = work / "sfx_pcm"
    cache_dir.mkdir(parents=True, exist_ok=True)
    decoded: dict[str, np.ndarray] = {}

    events = dedupe_sfx_events(sfx_events, min_gap_s=min_gap_s) if enhance_sfx else [
        (float(ev[0]), str(ev[1]).strip(), float(ev[2]) if len(ev) >= 3 else 0.20)
        for ev in sfx_events
        if len(ev) >= 2 and float(ev[0]) >= 0.0 and (float(ev[2]) if len(ev) >= 3 else 0.20) > 0.0
    ]
    semitones = compute_sfx_semitones(events, seed=seed) if enhance_sfx else [0.0] * len(events)

    rendered = 0
    for (t_sec, name, gain), st in zip(events, semitones):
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
        if enhance_sfx:
            clip = _pitch_shift_stereo(clip, st)
            lp_hz = 8000.0 if name == "chime" else (3200.0 if name == "impact-bass-1" else 5200.0)
            clip = _soft_lowpass_stereo(clip, lp_hz, sr=SR)
        start_idx = int(round(t_sec * SR))
        if start_idx >= n_samples:
            continue
        end_idx = min(n_samples, start_idx + len(clip))
        bed[start_idx:end_idx] += clip[: end_idx - start_idx] * np.float32(gain)
        rendered += 1
    if voice is not None and float(duck_db) > 0.0 and n_samples > 0:
        env = duck_gain(voice, n_samples, depth_db=float(duck_db)).astype(np.float32)
        bed = bed * env[:, None]
    return bed, rendered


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
        sfx_bed, sfx_count = _render_sfx_bed(sfx_events, n, work, voice=voice, seed=seed)
        premix = premix + sfx_bed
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
