"""Render three local visual A/B clips without rebuilding the full episode."""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import tempfile
from pathlib import Path

import cairo

from robotfilm.robot_story import Film, FPS, load_beats, normalize_timeline


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def shifted_shot(shot: dict, start: float, end: float) -> dict:
    s = copy.deepcopy(shot)
    for key in ("start", "end", "voice_end", "quote_at"):
        if key in s:
            s[key] = round(float(s[key]) - start, 3)
    for sub in s.get("subs", []):
        sub["start"] = round(max(0.0, float(sub["start"]) - start), 3)
        sub["end"] = round(max(0.0, float(sub["end"]) - start), 3)
    s["start"] = 0.0
    s["end"] = round(end - start, 3)
    s["voice_end"] = min(s["end"], max(0.0, float(s.get("voice_end", s["end"]))))
    if "quote_at" in s:
        s["quote_at"] = max(0.0, min(s["quote_at"], s["end"]))
    return s


def render_visual(folder: Path, shot: dict, out: Path) -> None:
    tl = normalize_timeline({"duration": shot["end"], "shots": [shot], "lang": "en", "scenery": False})
    beats = load_beats(folder)
    film = Film(folder, tl, 1920, 1080, beats, "en", "robot", None)
    frames = int(round(tl["duration"] * FPS))
    with tempfile.TemporaryDirectory(prefix="vagent-ab-") as tmp:
        raw = Path(tmp) / "visual.mp4"
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra",
                               "-s", "1920x1080", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                               "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(raw)],
                              stdin=subprocess.PIPE)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1920, 1080)
        for frame in range(frames):
            film.draw(cairo.Context(surf), frame / FPS)
            surf.flush()
            ff.stdin.write(bytes(surf.get_data()))
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("visual-only ffmpeg render failed")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(raw.read_bytes())


def mux_audio(video: Path, source: Path, start: float, duration: float, out: Path) -> None:
    audio = out.with_suffix(".audio.wav")
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(source),
         "-vn", "-ac", "2", "-ar", "48000", str(audio)])
    run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)])
    audio.unlink(missing_ok=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--improved", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--shots", default="1,4,9", help="comma-separated shot ids")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    timeline = json.loads((args.base / "timeline_en.json").read_text(encoding="utf-8"))
    video = args.base / "robot2/robot2_en_landscape.mp4"
    audio = args.base / "build/robot2_en/final_mix.wav"
    results = []
    names_by_id = {1: "organizational_overload", 3: "task_roles_on_board", 4: "code_failure_to_test",
                   9: "coordination_to_autonomy"}
    for shot_id in [int(x) for x in args.shots.split(",") if x.strip()]:
        shot = next(s for s in timeline["shots"] if int(s["id"]) == shot_id)
        start, end = float(shot["start"]), float(shot["end"])
        duration = end - start
        name = names_by_id.get(shot_id, f"shot_{shot_id}")
        original = args.out / f"{name}_A_original.mp4"
        improved_visual = args.out / f"{name}_B_visual.mp4"
        improved = args.out / f"{name}_B_improved.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(video),
             "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(original)])
        shifted = shifted_shot(shot, start, end)
        render_visual(args.improved, shifted, improved_visual)
        mux_audio(improved_visual, audio, start, duration, improved)
        improved_visual.unlink(missing_ok=True)
        results.append({"shot_id": shot_id, "name": name, "start_s": start, "end_s": end,
                        "duration_s": duration, "original": str(original), "improved": str(improved)})
    (args.out / "manifest.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
