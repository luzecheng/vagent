"""Prepare a versioned, full-duration screening cut before a series render."""

from __future__ import annotations

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from ..delivery import _inside
from ..qa.motion import digest
from . import editorial, refine, series, series_render
from .cinema_v3.workflow import _lock
from .v2.cache import save


def _check_mix(wav, job):
    import numpy as np
    import soundfile as sf

    with sf.SoundFile(wav) as audio:
        if (audio.channels, audio.samplerate, audio.frames) != (
            2, 48000, job["frames"] * 48000 // job["profile"]["fps"]
        ):
            raise ValueError("混音长度、声道或采样率与本集不符")
        audible = False
        for block in audio.blocks(blocksize=48000, dtype="float32"):
            if not np.isfinite(block).all():
                raise ValueError("本集混音含无效采样")
            audible = audible or bool(np.any(block))
        if not audible:
            raise ValueError("本集混音全程静音，请检查 build/mix.wav")


def _mux(silent, wav, target, job):
    """Copy every preview frame and encode the exact production mix."""
    profile, frames = job["profile"], job["frames"]
    series_render.verify_video(silent, profile, frames, preview=True)
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror",
        "-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(silent),
        "-protocol_whitelist", "file,pipe", "-f", "wav", "-i", str(wav),
        "-map", "0:V:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
        "-b:a", "192k", "-movflags", "+faststart", str(target),
    ], check=True)
    half = dict(profile, width=profile["width"] // 2, height=profile["height"] // 2)
    series_render.verify_video(target, half, frames)


def _binding(root, board, version):
    for name in ("preview.mp4", "preview.json", "review.json"):
        _inside(root, "build/series/" + name)
    silent = series_render._reviewed(root, version)
    approval = editorial.require(root, board, "preview")
    wav = _inside(root, "build/mix.wav")
    if not wav.is_file():
        raise ValueError("请提供本集 48 kHz 双声道 build/mix.wav")
    lang = board.get("lang", "zh")
    if lang not in ("zh", "en"):
        raise ValueError("本集分镜语言无效")
    return dict(version=version, lang=lang, preview_sha256=silent, mix_sha256=digest(wav),
                silent_review_sha256=digest(root / "build/series/review.json"), editorial=approval)


def _prepare_locked(root, board, job, version):
    """Called with the project lock held by either the CLI or the renderer."""
    inputs = _binding(root, board, version)
    wav = root / "build/mix.wav"
    proxy = _inside(root, f"build/series/preview_audio_{inputs['lang']}.mp4")
    manifest = _inside(root, proxy.with_suffix(".json"))
    if proxy.is_file() and manifest.is_file():
        try:
            cached = series.read(manifest)
        except ValueError:
            cached = {}
        if cached == dict(inputs, proxy_sha256=digest(proxy)):
            return proxy, cached

    _check_mix(wav, job)
    with TemporaryDirectory(dir=proxy.parent) as tmp:
        target = Path(tmp) / proxy.name
        _mux(proxy.parent / "preview.mp4", wav, target, job)
        if inputs != _binding(root, board, series_render._version(root, board)):
            raise ValueError("合成预审样片期间分镜、预演或混音改变，请重新预审")
        binding = dict(inputs, proxy_sha256=digest(target))
        target.replace(proxy)
        save(manifest, binding)
    return proxy, binding


def prepare_preview_review(folder: Path, lang: str) -> tuple[Path, dict]:
    """Prepare the audiovisual cut for an explicit video-review --stage preview."""
    root = refine._validate_project(folder)
    with _lock(root):
        board = series.cinema_edit(root, series.read(root / "animation.json"))
        if series_render.is_metal(board):
            from .metal import scene
            from .metal.pipeline import checked_root
            checked_root(root)
            board = scene.validate(board)
        if lang != board.get("lang", "zh"):
            raise ValueError("请求的预审语言与本集分镜不一致")
        return _prepare_locked(root, board, series.plan(board), series_render._version(root, board))


def require_approval(root, proxy, binding):
    from ..qa.review_evidence import review_options
    from ..qa.video_review import VideoReviewError, ensure_video_review

    result = ensure_video_review(
        root, proxy, binding["lang"], stage="preview", binding=binding,
        **review_options(),
    )
    if result.get("ok") is not True or result.get("status") != "passed":
        raise VideoReviewError("本次带声样片尚未通过审片，已停止正式渲染")


def check_unchanged(root, board, proxy, binding):
    current = _binding(root, board, series_render._version(root, board))
    if dict(current, proxy_sha256=digest(_inside(root, proxy))) != binding:
        raise ValueError("审片或渲染期间预演、混音或样片发生变化，请重新预审")
