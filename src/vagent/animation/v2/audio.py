"""Place versioned one-shots on the same integer clock as the rig and camera."""

from __future__ import annotations
import numpy as np
import soundfile as sf

from .assets import verify
from .cache import save
from .media import SPF, SR


def mix(root, name, frames, cues, *, bed=None):
    library = root / "library"
    sounds = verify(library)["sounds"]
    out = root / "build" / name
    out.mkdir(parents=True, exist_ok=True)
    score = np.zeros((frames * SPF, 2), dtype=np.float32)
    ledger = []
    if bed is not None:
        if bed.shape != score.shape:
            raise ValueError("Unexpected music bed length")
        score[:] = bed
    for item in cues:
        f = item["frame"]
        gain, pan = item.get("gain", 0.28), item.get("pan", 0)
        sound = item["sound"]
        if not (
            type(f) == int and 0 <= f < frames and -1 <= pan <= 1 and 0.0 < gain <= 2 and sound in sounds
        ):
            raise ValueError(f"Invalid audio event {item}")
        wav, rate = sf.read(library / sounds[sound], dtype="float32")
        if rate != SR or wav.ndim != 1:
            raise ValueError("Invalid sound library format")
        start = f * SPF
        samples = min(len(wav), len(score) - start)
        if "length" in item:
            samples = min(samples, int(item["length"] * SPF))
        if samples <= 0:
            raise ValueError("Invalid cue length")
        if samples < len(wav):
            wav = wav[:samples].copy()
            fade = min(samples, 900)
            wav[-fade:] *= np.linspace(1, 0, fade)
        score[start : start + samples] += wav[:, None] * (gain * np.sqrt([1 - pan, 1 + pan]))
        ledger.append(dict(item, source=sounds[sound], sample=start, samples=samples))
    peak = float(np.max(np.abs(score)))
    if not np.isfinite(peak) or peak < 0.002:
        raise ValueError("Invalid mix")
    score *= min(1, 0.84 / peak)
    score[-600:] *= np.linspace(1, 0, 600)[:, None]
    track = out / "mix.wav"
    sf.write(track, score, SR, subtype="PCM_24")
    save(out / "sound.json", dict(fps=30, sample_rate=SR, samples=len(score), cues=ledger))
    return track
