"""Deterministic media gates and opt-in, cached-only transcription."""
from __future__ import annotations

from difflib import SequenceMatcher

import numpy as np

from ..asr import normalise
from ..critic import _subtitle_findings
from .media import local_transcript, runs


def check(kind, verdict, expected, observed, evidence, suggestion, a=None, b=None, *,
          category="technical", dimension_id=None):
    return dict(category=category, type=kind, verdict=verdict, expected=expected, observed=observed,
                evidence=[evidence], repair_suggestion=suggestion, start_frame=a,
                end_frame_exclusive=b, dimension_id=dimension_id)


def technical(project, media, intent, signals, tags):
    meta = media.info
    expected = project.board
    yield check("frame_integrity", "pass", "逐帧解码成功，时间戳严格递增",
                f"已解码 {len(media.pts)} 帧", {"frames": len(media.pts), "time_base": meta["time_base"]},
                "", dimension_id=1)
    if project.expected_hash and not project.trusted:
        yield check("delivery_binding", "fail", "交付清单与媒体、镜头版本相符", "版本不匹配，已隔离旧测量",
                    {"actual": media.sha256, "recorded": project.expected_hash},
                    "核对来源并复验，禁止仅替换清单中的摘要。")
    if project.changed_board:
        yield check("pending_board", "needs_review", "确认使用已交付版本", "检测到未交付的分镜修改",
                    project.sources, "检查渲染版本和当前编辑稿。")
    if intent.fps and expected.get("fps") and abs(intent.fps - expected["fps"]) >= .01:
        raise ValueError("Intent clock does not match the storyboard")
    for name in ("width", "height", "fps"):
        value = intent.fps if name == "fps" and intent.fps else expected.get(name)
        if value:
            ok = abs(value-meta[name]) < 0.01
            yield check(name, "pass" if ok else "fail", str(value), str(meta[name]),
                        {name: meta[name]}, "按交付规格重新合成。")
    if meta["max_frame_interval_error"] > max(1e-4, .1/media.fps):
        yield check("pts_gap", "needs_review", "时间戳符合交付时钟", "检测到非均匀帧间隔",
                    {"max_interval_error": meta["max_frame_interval_error"]}, "检查变帧率或丢帧。", dimension_id=1)
    duration = project.timeline.get("duration")
    if duration and abs(float(duration) - media.duration) > 0.25:
        yield check("duration", "fail", str(duration), str(media.duration), {"seconds": media.duration},
                    "检查裁剪点、片尾和时间轴版本。")
    for f in _subtitle_findings(project.shots, media.duration):
        a, b = media.span(max(0, f.timestamp_s), f.timestamp_s + 1/media.fps)
        yield check("subtitle_timing", "fail", "字幕时段不重叠且在片内", f.evidence,
                    {"timeline_s": f.timestamp_s}, "修正字幕时间轴并复核烧录结果。", a, b)
    if tags.get("audio"):
        if media.sound is None:
            yield check("missing_audio", "fail", "要求有音轨", "未找到音频流",
                        {"audio": None}, "从已验证的混音重新封装。")
        elif meta["pcm_peak"] < 1e-5:
            yield check("silent_track", "fail", "要求可听声音", "解码后整轨静音",
                        {"pcm_peak": meta["pcm_peak"]}, "核对合成时的音源、增益与静音设置。",
                        0, len(media.pts), dimension_id=23)
        else:
            yield check("audible_track", "pass", "音轨存在且非全静音", "存在非零音频",
                        {"pcm_peak": meta["pcm_peak"]}, "")
    elif tags.get("audio") is False and media.sound is not None and meta["pcm_peak"] > 1e-4:
        yield check("unexpected_sound", "fail", "指定全片无声", "发现声音", meta, "移除非预期声音。")
    if media.sound is not None:
        if abs(meta["audio_seconds"] + meta["audio_offset"] - media.duration) > .25:
            yield check("av_duration", "fail", "音视频结束点偏差不超过 250 ms", "轨道时长不匹配",
                        meta, "核对混音和视频的结束点。")
        if meta["pcm_peak"] >= 1:
            yield check("mix_peak", "needs_review", "最终混音保留动态余量", "解码峰值达到满幅",
                        {"peak": meta["pcm_peak"]}, "听审削波并测量真峰值。")
    for signal, threshold, ignored, name, minimum in (
        ("pixels.luma", 2, intent.allow_black, "black_frame", 1),
        ("pixels.change", 1e-8, intent.allow_hold, "frozen_frames", max(3, round(media.fps*.4))),
    ):
        mask = signals[signal] < threshold
        for i, j in ignored:
            mask[i:j] = False
        for a, b in runs(mask):
            if b-a < minimum:
                continue
            # Intentionally black fades and identical thumbnails are not proof of damage.
            yield check(name, "needs_review", "非计划黑场或静帧需核实", f"连续 {b-a} 帧触发画面检查",
                        {"signal": signal, "max": float(signals[signal][a:b].max())},
                        "对照已验收底片或淡入淡出、表演停顿计划。", a, b, dimension_id=1)


def speech(project, media, tags, model):
    if not (tags.get("speech") or tags.get("forbid_speech")) or media.sound is None:
        return
    requirement = "成片回听符合该语种旁白" if tags.get("speech") else "禁止对白"
    if not model or media.info["pcm_peak"] < 1e-5:
        yield check("speech_alignment", "unknown", requirement, "缺少可用的独立语音转录",
                    {"model": model}, "启用本机已缓存的 ASR 或交听审。", category="semantic", dimension_id=23)
        return
    try:
        words = local_transcript(media, model, project.lang)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        yield check("speech_alignment", "unknown", requirement, "本地 ASR 不可用",
                    {"model": model, "reason": type(exc).__name__}, "核对离线模型与依赖。", category="semantic", dimension_id=23)
        return
    if tags.get("forbid_speech"):
        yield check("unexpected_speech", "needs_review" if words else "unknown", requirement,
                    "回听检测到疑似人声" if words else "未识别到可辨词句",
                    {"words": words[:12]}, "人工复核配乐、拟声与对白。", category="semantic", dimension_id=23)
        return
    lines = [s for s in project.shots if s["source_text"]]
    reference = " ".join(s["source_text"] for s in lines) or project.script
    if not reference or not words:
        yield check("speech_alignment", "unknown", requirement, "没有对应旁白或可辨词句",
                    {"model": model}, "人工听审。", category="semantic", dimension_id=23)
        return

    def compare(ref, heard):
        normalized = [normalise(t, project.lang).lower() for t in (ref, heard)]
        return SequenceMatcher(None, *normalized, autojunk=False).ratio()

    score = compare(reference, "".join(w["text"] for w in words))
    yield check("speech_alignment", "needs_review" if score < .70 else "pass",
                requirement, f"整片转录字符匹配率 {score:.3f}",
                {"ratio": score, "threshold": .70, "model": model, "word_count": len(words),
                 "reference": "shots" if lines else "script", "transcript": words},
                "对照声轨与文字确认串片或漏读。", 0, len(media.pts), category="semantic", dimension_id=23)
    for s in lines:
        heard = "".join(w["text"] for w in words if s["start"] <= (w["start"]+w["end"])/2 < s["end"])
        ratio = compare(s["source_text"], heard)
        if ratio < .45:
            yield check("speech_window", "needs_review", s["source_text"],
                        heard or "无可辨语句", {"ratio": ratio, "threshold": .45, "model": model},
                        "检查旁白语种、句组边界和镜头时钟。", s["start_frame"], s["end_frame_exclusive"],
                        category="semantic", dimension_id=23)
