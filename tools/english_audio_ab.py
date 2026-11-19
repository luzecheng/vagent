"""Create short local English TTS A/B samples and measure source silence runs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf

from vagent.qa.asr import transcribe
from vagent.tts.kokoro import KokoroProvider


TERMS = "AI agents can plan a website, write code, and inspect an API or CLI failure."
LONG = "If the code keeps failing, strengthen testing; if video quality is unstable, add visual review."


def write(path: Path, audio: np.ndarray, sr: int = 24000) -> float:
    sf.write(path, audio, sr)
    return round(len(audio) / sr, 3)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    voice_path = args.episode / "build/voice_en.wav"
    audio, sr = sf.read(voice_path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)

    # Source A/B for the recurring pause: the first sentence boundary in shot 1.
    pause_a = audio[int(6.0 * sr):int(8.8 * sr)]
    write(args.out / "pause_A_original.wav", pause_a, sr)
    # Remove only the detected quiet excess from this listening sample; this is an
    # experiment, not a production timeline change.
    compact = np.concatenate([audio[int(6.0 * sr):int(7.12 * sr)], audio[int(7.50 * sr):int(8.8 * sr)]])
    write(args.out / "pause_B_compacted.wav", compact, sr)

    provider = KokoroProvider(Path("models"), "v1.0")
    rows = []
    for name, text in (("technical_terms", TERMS), ("long_phrase", LONG)):
        for label, voice in (("A_current_michael", "am_michael"), ("B_alternate_sarah", "af_sarah")):
            speech = provider.synth(text, "en", voice, 1.0)
            path = args.out / f"{name}_{label}.wav"
            seconds = write(path, speech.audio)
            rows.append({"sample": name, "label": label, "voice": voice, "text": text,
                         "path": str(path), "duration_s": seconds,
                         "asr": transcribe(speech.audio, 24000, "en")})
    manifest = {"source_audio": str(voice_path), "source_duration_s": round(len(audio) / sr, 3),
                "source_asr": transcribe(audio, sr, "en"), "samples": rows,
                "pause_samples": ["pause_A_original.wav", "pause_B_compacted.wav"],
                "note": "Whisper checks pronunciation intelligibility, not naturalness."}
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
