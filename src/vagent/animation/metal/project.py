"""Create a local editable project. The included sample gets its own short sound design."""
from pathlib import Path
import shutil

from .. import series, series_review
from ..v2.cache import save
from . import scene


def _sample_score(path):
    import numpy as np
    import soundfile

    clock = np.arange(4 * 48000) / 48000
    mix = np.zeros((len(clock), 2))
    for start, freq, amplitude, decay, pan in [
        (0, 174.61, .085, 1.2, 0), (0, 261.63, .07, 1.8, -.35),
        (1.2, 87.31, .42, .26, 0), (1.2, 698.46, .19, .85, .12),
        (1.6, 349.23, .16, 1.3, -.15), (1.9, 523.25, .13, .81, -.4),
        (2.2, 659.25, .14, 1, .42), (2.5, 783.99, .11, .9, -.45),
        (2.8, 1046.5, .089, .8, .24), (3.1, 1396.91, .06, .55, .48),
    ]:
        age = np.maximum(clock - start, 0)
        envelope = (1 - np.exp(-age * 280)) * np.exp(-age / decay)
        phase = 2 * np.pi * freq * age
        tone = amplitude * envelope * (np.sin(phase) + .15 * np.sin(2.01 * phase))
        mix += tone[:, None] * np.array([1 - pan, 1 + pan])
    mix *= np.clip((4 - clock) / .55, 0, 1)[:, None]
    soundfile.write(path, mix, 48000, subtype="PCM_24")


def scaffold(folder, *, script=None, mix=None, title=None, lang=None):
    root = Path(folder).absolute()
    if root.is_symlink() or root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise ValueError("请用空目录创建 Metal 工程，现有工程请直接预演")
    template = Path(__file__).with_name("example.json") if script is None else Path(script)
    if template.suffix.lower() != ".json" or template.is_symlink():
        raise ValueError("Metal 需要本地 JSON 分镜，省略输入可生成可编辑的示例")
    raw = series.read(template)
    if title is not None:
        raw["title"] = title
    if lang is not None:
        raw["lang"] = lang
    board = scene.validate(raw)
    if mix is not None:
        mix = Path(mix)
        if mix.is_symlink() or not mix.is_file() or mix.suffix.lower() != ".wav":
            raise ValueError("请指定本地 WAV 混音")
        series_review._check_mix(mix, scene.plan(board))
    (root / "build").mkdir(parents=True)
    track = root / "build/mix.wav"
    if mix is not None:
        shutil.copyfile(mix, track)
    elif script is None:
        _sample_score(track)
    save(root / "animation.json", raw)
    return board

