"""Local CAMPPlus verification for reference-locked CosyVoice narration."""

from __future__ import annotations

from functools import lru_cache
import hashlib
from pathlib import Path
import warnings

import numpy as np
from scipy.signal import resample_poly
import soundfile as sf

from ..config import PROJECT
from ..tts.base import SR

MODEL = PROJECT / "engines/cosyvoice/pretrained_models/CosyVoice2-0.5B/campplus.onnx"
# Conservative review floors, not probabilities. Short clips have less speaker evidence.
REFERENCE_FLOOR = 0.65
NEIGHBOR_FLOOR = 0.60


@lru_cache(maxsize=1)
def _session():
    if not MODEL.is_file():
        warnings.warn("CAMPPlus model unavailable. Speaker similarity check skipped.")
        return None
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return ort.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])


@lru_cache(maxsize=1)
def _filters():
    # CosyVoice frontend uses Kaldi log filter banks at 16 kHz, without dither.
    bins = np.log1p(np.fft.rfftfreq(512, 1 / 16000) / 700)
    edges = np.linspace(np.log1p(20 / 700), bins[-1], 82)
    distance = np.abs(bins[:, None] - edges[None, 1:-1]) / (edges[1] - edges[0])
    return np.maximum(1 - distance, 0).astype(np.float32)


def embedding(audio, rate):
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if len(audio) < rate * 0.8 or np.max(np.abs(audio)) < 0.001:
        return None
    session = _session()
    if session is None:
        return None
    x = resample_poly(audio.astype(np.float32), 16000, rate)
    frames = np.lib.stride_tricks.sliding_window_view(x, 400)[::160]
    frames = frames - frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1]
    frames[:, 0] *= 0.03
    frames *= np.hanning(400) ** 0.85
    power = np.abs(np.fft.rfft(frames, 512)) ** 2
    features = np.log(np.maximum(power @ _filters(), np.finfo(np.float32).eps))
    centered = (features - features.mean(axis=0)).astype(np.float32)
    vector = session.run(None, {session.get_inputs()[0].name: centered[None]})[0].flatten()
    return vector / max(float(np.linalg.norm(vector)), 1e-9)


@lru_cache(maxsize=16)
def _reference(profile: str):
    _, kind, name, digest, _ = profile.split(":")
    if kind != "cv2" or not name or Path(name).name != name:
        return None
    path = PROJECT / "engines/prompts" / f"{name}.wav"
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        warnings.warn(f"Original voice reference unavailable for {name}. Speaker check skipped.")
        return None
    return embedding(*sf.read(path, dtype="float32"))


def profile_of(notes):
    return next((n for n in notes if n.startswith("zero_shot:cv2:") and n.count(":") == 4), None)


def measure(audio, profile, previous=None):
    if not profile:
        return {}, None
    ref = _reference(profile)
    if ref is None:
        return {}, None
    vector = embedding(audio, SR)
    if vector is None:
        return {}, None
    score = round(float(vector @ ref), 4)
    neighbor = round(float(vector @ previous), 4) if previous is not None else None
    floor = REFERENCE_FLOOR if len(audio) >= SR * 2 else REFERENCE_FLOOR - 0.08
    anomalous = score < floor or (neighbor is not None and neighbor < NEIGHBOR_FLOOR and score < 0.72)
    return {"reference": score, "previous": neighbor, "flagged": anomalous}, vector


def audit_track(audio, sentences, offset=0.0):
    """Measure actual PCM, including reused takes and master audio after mixing."""
    results = []
    previous = {}
    for row in sentences:
        profile = profile_of(row.get("notes", []))
        if not profile:
            continue
        start = row["start_sample"] - round(offset * SR)
        end = row["end_sample"] - round(offset * SR)
        stats, vector = measure(audio[max(0, start) : max(0, end)], profile, previous.get(profile))
        if stats:
            previous[profile] = vector
            results.append({"id": row["id"], **stats})
    return results
