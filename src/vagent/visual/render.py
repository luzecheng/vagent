"""Render a 20-30 second sample from a visual plan, reusing narration, subtitles and the classic engine."""
from __future__ import annotations

import json
import zlib
from pathlib import Path

from .. import config as configmod
from ..audio import narration as narr
from ..audio.mix import mix as mix_audio
from ..log import RunLog
from ..render import engine
from ..render.theme import theme as make_theme, variant as make_variant
from ..script.parse import Script, estimate_seconds
from ..subtitles import segment
from .schema import VisualPlan, bound_plan, merge_continues, to_scene_specs


def _shot_seconds(shot, by_id: dict, config: dict) -> float:
    ids = [sentence_id for sentence_id in shot.sentences if sentence_id in by_id]
    return estimate_seconds(Script("", [by_id[i] for i in ids]), "zh", config)


def sample_plan(plan: VisualPlan, script: Script, config: dict, seconds: float = 25.0):
    """Choose a contiguous window of whole shots whose estimated narration fits 20-30 s.

    A prefix is preferred; if the prefix overshoots, a later window (e.g. shots 2-3) is
    used rather than cutting a sentence in half.
    """
    merged = merge_continues(plan)
    by_id = {s.id: s for s in script.sentences}
    estimates = [_shot_seconds(shot, by_id, config) for shot in merged.shots]
    low, high = max(0.0, seconds - 5.0), seconds + 2.0
    candidates = []
    for start in range(len(merged.shots)):
        total = 0.0
        for end in range(start, len(merged.shots)):
            total += estimates[end]
            if low <= total <= high:
                candidates.append((start, end, total))
            if total > high:
                break
    if candidates:
        def rank(candidate):
            start, end, total = candidate
            diversity = len({shot.component for shot in merged.shots[start:end + 1]})
            return (-diversity, abs(total - seconds), start, -(end - start))

        start, end, _ = min(candidates, key=rank)
        selected = merged.shots[start:end + 1]
    else:
        selected = []
        total = 0.0
        for shot, estimate in zip(merged.shots, estimates):
            if selected and total + estimate > seconds + 5:
                break
            selected.append(shot)
            total += estimate
            if total >= seconds:
                break
        if not selected:
            selected = [merged.shots[0]]

    ids = [sentence_id for shot in selected for sentence_id in shot.sentences]
    subset = Script(script.raw, [by_id[i] for i in sorted(ids) if i in by_id])
    total = estimate_seconds(subset, "zh", config)
    sub = VisualPlan(title=merged.title, summary=merged.summary, shots=selected)
    return sub, subset, round(total, 2)


def render_sample(plan: VisualPlan, script: Script, out: Path, config: dict,
                  seconds: float = 25.0, log=None) -> dict:
    out = Path(out)
    if log is None:
        log = RunLog(quiet=True)
    (out / "build").mkdir(parents=True, exist_ok=True)
    sub, subset, estimated = sample_plan(plan, script, config, seconds)

    narration = narr.narrate(subset, "zh", config, log)
    narr.save(narration, out / "build", "zh")
    screens = segment.build(narration.timeline, "zh", config)
    narration.timeline["screens"] = [screen.__dict__ for screen in screens]
    (out / "build" / "timeline.json").write_text(
        json.dumps(narration.timeline, ensure_ascii=False, indent=1), encoding="utf-8")
    specs = to_scene_specs(sub, narration.timeline)

    theme = make_theme(config, "zh")
    variant = make_variant("zh_shipinhao", 1080, 1920)
    fps = config["video"]["fps"]
    seed = zlib.crc32(script.text.encode("utf-8")) & 0xFFFFFFFF
    audio, stats = mix_audio(out / "build/zh.wav", narration.duration, seed, out / "build/mix",
                             music=configmod.music(config))
    clips = engine.render_scenes(specs, theme, variant, fps, config["paths"]["cache"], log)
    subs = engine.subtitle_images(narration.timeline["screens"], theme, variant, out / "build/subs")
    watermark = engine.watermark_image(theme.watermark, theme, variant, out / "build/wm")
    engine.composite(clips, subs, audio, out / "sample.mp4", variant, fps, out / "build/compose",
                     watermark, duration=narration.duration)

    bound = bound_plan(sub, specs, narration.timeline)
    (out / "visual_plan_bound.json").write_text(json.dumps(bound, ensure_ascii=False, indent=2),
                                                encoding="utf-8")
    if log:
        log.event("visual", f"sample written: {narration.duration:.1f}s, {len(specs)} shots")
    return {"out": out, "sample": out / "sample.mp4", "duration": round(narration.duration, 2),
            "estimated": estimated, "bound": bound, "audio": stats, "shots": len(specs)}
