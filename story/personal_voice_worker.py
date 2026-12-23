"""Run inside the local MLX environment. Reserve stdout for one reply per take."""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import sys


def run(folder: Path, model_name: str, output: Path, replies) -> None:
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      HF_HUB_DISABLE_IMPLICIT_TOKEN="1", TOKENIZERS_PARALLELISM="false")
    import mlx.core as mx
    from mlx_audio.tts.utils import load_model
    import numpy as np
    import soundfile as sf

    audio, sr = sf.read(folder / "ref.wav", dtype="float32")
    transcript = (folder / "ref.txt").read_text(encoding="utf-8").strip()
    if (sr != 24000 or audio.ndim != 1 or len(audio) < sr or not transcript
            or not np.isfinite(audio).all() or audio.std() < .001):
        raise ValueError("参考音色需要有效的 24 kHz 单声道录音及对应文字")
    reference = mx.array(audio)
    model = load_model(str(folder / model_name))
    for line in sys.stdin:
        req = json.loads(line)
        mx.random.seed(req["seed"])
        chunks = []
        for segment in model.generate(text=req["text"], lang_code={"zh": "chinese", "en": "english"}[req["lang"]],
                                      ref_audio=reference, ref_text=transcript, temperature=.73, top_p=.94,
                                      top_k=44, repetition_penalty=1.05, max_tokens=req["limit"], verbose=False):
            if int(segment.sample_rate) != 24000:
                raise ValueError("克隆语音采样率异常")
            chunks.append(np.asarray(segment.audio, dtype=np.float32).reshape(-1))
        y = np.concatenate(chunks)
        if len(y) < 2400 or not np.isfinite(y).all() or y.std() < .001:
            raise ValueError("本地合成语音无效")
        sf.write(output, y * min(1., .94 / abs(y).max()), sr)
        mx.clear_cache()
        print(json.dumps({"ok": True}), file=replies, flush=True)


if __name__ == "__main__":
    with contextlib.redirect_stdout(sys.stderr):
        try:
            run(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), sys.__stdout__)
        except Exception as exc:
            print(json.dumps({"error": str(exc)}), file=sys.__stdout__, flush=True)
            raise SystemExit(1) from exc
