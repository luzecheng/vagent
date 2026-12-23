"""Offline controlled-media benchmark for Critic V2.

Run from the repository root:
    PYTHONPATH=src .venv/bin/python tools/critic_v2_benchmark.py --out NEW_DIR
    # Optional: --narration-root output  (two local, timed voice excerpts)

This is a deterministic diagnostic, not a held-out perceptual accuracy estimate.
Each MP4 has one target obligation. Motion, colour and cue probes are declared
in advance. Narration is pre-aligned by script, not recognized by the detector.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw
import soundfile as sf

FPS, FRAMES, RATE = 24, 96, 48_000
WIDTH, HEIGHT = 288, 162
KINDS = {
    "script_visual": "semantic",
    "missing_action": "action",
    "wrong_order": "action",
    "sound_sync": "action",
    "appearance": "character",
    "prop_loss": "character",
    "missing_payoff": "narrative",
    "reaction_delay": "rhythm",
}
VARIANTS = ("normal", "fault", "legal")
VOICE = (
    ("2026-12-10_AI淘金", "这是两种完全不同的商业逻辑。"),
    ("2026-12-10_不要只学习工具而要用工具创造", "100小时之后，两个人会有什么不同？"),
)
RED, GREEN, BLUE = (235, 62, 48), (58, 232, 92), (42, 106, 251)
GOLD, PAPER = (250, 222, 80), (235, 236, 229)


def contract(kind, family, narrated=False):
    """One frozen contract per family, unchanged across all three variants."""
    shift = family * 4
    tags = dict(audio=True, speech=narrated, text=True, human=False)
    roi = [0.55, 0.22, 0.87, 0.78] if family == 0 else [0.13, 0.22, 0.45, 0.78]
    side = "右" if family == 0 else "左"
    # Begin, duration, channel, expected evidence. The target area is mirrored
    # in the second layout. A distractor outside the ROI is intentionally legal.
    targets = {
        "script_visual": (12, 24, "red", VOICE[family][1] + f"画面成对出现，{side}侧红色对象可见。"),
        "missing_action": (24, 8, "blue", f"蓝球跳入{side}上方的目标区。"),
        "appearance": (18, 14, "red", "角色的红色上衣保持可见。"),
        "prop_loss": (30, 12, "green", "绿色道具在持有期间保持可见。"),
        "missing_payoff": (48, 12, "blue", "取得钥匙后，蓝色奖励出现。"),
    }
    rules = dict(id="target", category=KINDS[kind], type=kind)
    if kind in targets:
        start, duration, colour, text = targets[kind]
        if kind == "missing_action":
            roi[1], roi[3] = 0.10, 0.43
        event = dict(**rules, start_frame=start + shift, end_frame_exclusive=start + shift + duration,
                     roi=roi, signal="pixels." + colour, threshold=0.13,
                     min_frames=duration, expected=text)
        return dict(fps=FPS, tags=tags, events=[event])
    tags.update(action=True, timed_event=True)
    if kind == "sound_sync":
        tags["sfx"] = True
    minimum, maximum, description = {
        "wrong_order": (1, 32, "先亮绿灯，再亮红灯。"),
        "sound_sync": (-1, 1, "敲击声与绿灯闪亮同步。"),
        "reaction_delay": (6, 16, "绿灯亮后停顿，再亮红灯作回应。"),
    }[kind]
    cue = dict(start_frame=2, end_frame_exclusive=80, min_frames=3, threshold=0.05)
    first = dict(**cue, id="cue", signal="pixels.green")
    second = dict(**cue, id="reply", signal="audio.rms" if kind == "sound_sync" else "pixels.red")
    relation = dict(**rules, left="cue", right="reply", min_delay=minimum,
                    max_delay=maximum, expected=description)
    return dict(fps=FPS, tags=tags, events=[first, second], relations=[relation])


def _sound(narration_root, family):
    """Use only the designated sentence of a locally produced voice track."""
    folder, claim = VOICE[family]
    source = Path(narration_root) / folder
    doc = json.loads((source / "timeline.json").read_text(encoding="utf-8"))
    row = next(s for s in doc["shots"] if s["narration"] == claim)
    with sf.SoundFile(source / "build/voice.wav") as wav:
        start, stop = [round(row[k] * wav.samplerate) for k in ("start", "end")]
        wav.seek(start)
        clip = wav.read(stop - start, dtype="float32", always_2d=True).mean(axis=1)
        if len(clip) != stop - start or np.max(np.abs(clip), initial=0) < 0.01:
            raise ValueError("Missing timed voice excerpt")
        return np.interp(np.arange(round(len(clip) * RATE / wav.samplerate)) * wav.samplerate / RATE,
                         np.arange(len(clip)), clip)


def _mix(kind, family, variant, voice):
    t = np.arange(FRAMES * RATE // FPS) / RATE
    if voice is not None:
        return np.pad(voice, (0, len(t) - len(voice)))
    mix = 0.016 * np.sin(2 * np.pi * 180 * t)
    if kind == "sound_sync":
        onset = 24 + family * 4 + {"normal": 0, "legal": 1, "fault": 6}[variant]
        a = onset * RATE // FPS
        local = t[:5 * RATE // FPS]
        mix[a:a+len(local)] += 0.38 * np.sin(2 * np.pi * 760 * local)
    return mix


def _pictures(kind, family, variant):
    """Render coarse diagnostic markers. No annotations are painted into the media."""
    fault, legal = variant == "fault", variant == "legal"
    x, other = (204, 84) if family == 0 else (84, 204)
    for frame in range(FRAMES):
        t = frame - 4 * family
        picture = Image.new("RGB", (WIDTH, HEIGHT), (27, 34, 43))
        pen = ImageDraw.Draw(picture)
        pen.line((16, 132, 272, 132), fill=(95, 112, 126), width=2)
        pen.rounded_rectangle((14, 145, 16 + frame * 8 // 3, 151), 2, fill=PAPER)
        if legal:
            # Moving foreground outside the probe, or an allowed timing edge.
            pen.ellipse((other - 14, 4, other + 14, 30), fill=BLUE)
        if kind == "script_visual":
            for cx in ([other] if fault and 12 <= t < 36 else [x, other]):
                colour = RED if cx == x else BLUE
                if family:
                    pen.ellipse((cx-15, 34, cx+15, 64), fill=PAPER)
                    pen.rounded_rectangle((cx-24, 68, cx+24, 123), 12, fill=colour)
                else:
                    pen.rounded_rectangle((cx-30, 47, cx+30, 117), 7, fill=colour)
                    pen.line((cx-18, 67, cx+18, 67), fill=PAPER, width=3)
        elif kind == "missing_action":
            y = 111 if fault else min(111, 33 + (t - 28) ** 2 // 2)
            pen.ellipse((x-20, y-20, x+20, y+20), fill=BLUE)
        elif kind == "appearance":
            colour = BLUE if fault and 18 <= t < 32 else RED
            pen.ellipse((x-16, 31, x+16, 63), fill=PAPER)
            pen.rounded_rectangle((x-23, 67, x+23, 126), 14, fill=colour)
        elif kind == "prop_loss":
            pen.line((other, 95, x-12, 95), fill=PAPER, width=9)
            if not (fault and 30 <= t < 42):
                pen.rounded_rectangle((x-24, 54, x+24, 113), 5, fill=GREEN)
            if legal and 42 <= t < 54:
                pen.rectangle((x-31, 51, x+31, 131), fill=PAPER)
        elif kind == "missing_payoff":
            if 12 <= t < 35:
                pen.ellipse((other-20, 60, other+10, 90), outline=GOLD, width=6)
                pen.line((other, 75, other+42, 75), fill=GOLD, width=6)
            pen.rectangle((x-30, 94, x+30, 128), fill=GOLD)
            if not fault and 48 <= t < 70:
                pen.polygon([(x, 34), (x+28, 62), (x, 92), (x-28, 62)], fill=BLUE)
        else:
            green = 24 <= t < 33
            start = (14 if kind == "wrong_order" else 52) if fault else (40 if legal else 35)
            red = kind != "sound_sync" and start <= t < start + 9
            pen.ellipse((other-34, 46, other+34, 114), fill=GREEN if green else PAPER)
            pen.ellipse((x-34, 46, x+34, 114), fill=RED if red else PAPER)
        yield picture.tobytes()


def render(video, kind, family, variant, *, voice=None):
    with TemporaryDirectory() as work:
        wav = Path(work) / "mix.wav"
        sf.write(wav, _mix(kind, family, variant, voice), RATE, subtype="PCM_16")
        subprocess.run([
            "ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-", "-i", str(wav),
            "-c:v", "libx264", "-threads", "1", "-preset", "ultrafast", "-crf", "15",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", str(RATE), "-ac", "2", str(video),
        ], input=b"".join(_pictures(kind, family, variant)), check=True)


def label(kind, family, variant):
    """Predeclared injection times; no measured results are visible here."""
    start = dict(script_visual=12, missing_action=24, wrong_order=14, sound_sync=30,
                 appearance=18, prop_loss=30, missing_payoff=48, reaction_delay=52)[kind]
    fault = variant == "fault"
    first = {"missing_action": 16, "sound_sync": 24, "reaction_delay": 35}.get(kind, start)
    return dict(type=kind, category=KINDS[kind], event_id="target", family=family, variant=variant,
                defective=fault, first_changed_frame=first + family * 4 if fault else None,
                start_frame=start + family * 4 if fault else None)


def predict(report):
    """Select one target without consulting the expected class or onset."""
    rows = report["checks"]
    if any(row.get("category") == "technical" and row.get("verdict") in ("fail", "error")
           for row in rows):
        return {"verdict": "error", "reason": "technical failure"}
    targets = [r for r in rows if r.get("event_id") == "target"]
    if len(targets) != 1:
        return {"verdict": "unknown", "reason": "target absent or ambiguous"}
    return {k: targets[0].get(k) for k in
            ("type", "category", "event_id", "verdict", "start_frame", "end_frame_exclusive", "observed")}


def score(gold, predictions):
    """Count only explicit, correctly attributed decisions. Missing predictions abstain."""
    if set(predictions) - set(gold):
        raise ValueError("predictions contain unknown video IDs")
    tp = tn = fp = fn = abstain = positive = errors = 0
    offsets = []
    for key, label_row in gold.items():
        pred = predictions.get(key, {})
        truth = label_row["defective"]
        positive += int(truth)
        if pred.get("verdict") == "error":
            errors += 1
        if pred.get("verdict") not in ("pass", "fail") or any(
            pred.get(k) != label_row[k] for k in ("type", "category", "event_id")
        ):
            abstain += 1
            continue
        alarm = pred["verdict"] == "fail"
        if truth and alarm:
            tp += 1
            if type(pred.get("start_frame")) is int:
                offsets.append(abs(pred["start_frame"] - label_row["start_frame"]))
        elif truth:
            fn += 1
        elif alarm:
            fp += 1
        else:
            tn += 1

    def ratio(n, d):
        return n / d if d else None

    decided = tp + tn + fp + fn
    mae = ratio(sum(offsets), len(offsets))
    return dict(
        cases=len(gold), tp=tp, tn=tn, fp=fp, fn=fn, abstained=abstain, errors=errors,
        coverage=ratio(decided, len(gold)), accuracy=ratio(tp + tn, decided),
        accuracy_all=ratio(tp + tn, len(gold)), precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn), end_to_end_recall=ratio(tp, positive),
        false_positive_rate=ratio(fp, fp + tn), timed_hits=len(offsets),
        onset_mae_frames=mae, onset_mae_ms=None if mae is None else mae * 1000 / FPS,
    )


def _save(path, data):
    raw = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode() + b"\n"
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


def run(out: Path, narration_root: Path | None = None):
    from vagent.qa.v2.engine import audit

    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    gold, predicted = {}, {}
    generation = inference = 0.0
    for family in (0, 1):
        narration = _sound(narration_root, family) if narration_root is not None else None
        for kind in KINDS:
            voice = narration if kind == "script_visual" else None
            intent = contract(kind, family, voice is not None)
            for variant in VARIANTS:
                # Opaque paths, identical requests across matched variants.
                key = sha256(f"v1:{family}:{kind}:{variant}".encode()).hexdigest()[:16]
                gold[key] = label(kind, family, variant)
                folder = out / "inputs" / key
                folder.mkdir(parents=True)
                video = folder / "clip.mp4"
                _save(folder / "intent.json", intent)
                start = perf_counter()
                render(video, kind, family, variant, voice=voice)
                generation += perf_counter() - start
                start = perf_counter()
                try:
                    report = audit(folder, video, json.loads((folder / "intent.json").read_text()))
                    decision = predict(report)
                except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                    decision = {"verdict": "error", "reason": str(exc)}
                elapsed = perf_counter() - start
                inference += elapsed
                predicted[key] = dict(decision, seconds=elapsed, sha256=sha256(video.read_bytes()).hexdigest())
    # Predictions are sealed before the answer key is written or read by the scorer.
    prediction_digest = _save(out / "predictions.json", predicted)
    _save(out / "gold.json", gold)
    by_type = {}
    for kind in KINDS:
        group = {k: v for k, v in gold.items() if v["type"] == kind}
        by_type[kind] = score(group, {k: predicted[k] for k in group})
    result = dict(
        schema="vagent.critic-diagnostic/1", fps=FPS, frames_each=FRAMES, layout_families=2,
        predictions_sha256=prediction_digest,
        semantic_input="local_timed_voice" if narration_root is not None else "script_only",
        limits=[
            "Controlled synthetic clips with one scored obligation per clip. No held-out accuracy estimate.",
            "Script-to-picture uses a declared pair of objects and timed colour probes, not speech recognition.",
            "The payoff probe checks a required visible consequence, not general narrative comprehension.",
            "Onset targets use the expected window start for missing states and measured-event convention for relations.",
        ],
        metrics=score(gold, predicted), by_type=by_type,
        cost=dict(media_seconds=len(gold) * FRAMES / FPS, render_seconds=generation,
                  audit_seconds=inference, audit_seconds_per_video_minute=inference * 60 * FPS / (len(gold) * FRAMES),
                  model_calls=0, paid_api_calls=0),
    )
    _save(out / "summary.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New directory, never overwritten")
    parser.add_argument("--narration-root", type=Path, help="Optional Vagent output with the two local recordings")
    args = parser.parse_args()
    result = run(args.out, args.narration_root)
    print(json.dumps(result["metrics"], indent=2))
    print(args.out / "summary.json")
    return 0 if result["metrics"]["accuracy_all"] == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
