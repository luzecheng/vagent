"""Bridge between Vagent's shared TTS/timeline pipeline and the ～GRACE (HyperFrames + HFKit) engine.

Usage:
    .venv/bin/python -m grace.bridge scaffold <episode_dir> --lang zh
    .venv/bin/python -m grace.bridge check    <episode_dir> --lang zh
    .venv/bin/python -m grace.bridge snapshot <episode_dir> --lang zh --at 5,20,40
    .venv/bin/python -m grace.bridge preview  <episode_dir> --lang zh [--stop|--status]
    .venv/bin/python -m grace.bridge render   <episode_dir> --lang zh
"""
from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

KIT_DIR = Path(__file__).resolve().parent / "kit"
DEFAULT_PLUGIN_CLI = Path.home() / ".gemini/antigravity-cli/skills/hyperframes/scripts/plugin-cli.mjs"


def find_hyperframes_cli() -> list[str] | None:
    """Locate a working HyperFrames CLI command prefix, or return None if unavailable."""
    env_cli = os.environ.get("VAGENT_HYPERFRAMES_CLI", "").strip()
    node_bin = shutil.which("node")
    if env_cli:
        p = Path(env_cli).expanduser()
        if p.is_file():
            if p.suffix in (".mjs", ".js", ".cjs"):
                return [node_bin, str(p)] if node_bin else None
            if os.access(p, os.X_OK):
                return [str(p)]

    if DEFAULT_PLUGIN_CLI.is_file() and node_bin:
        return [node_bin, str(DEFAULT_PLUGIN_CLI)]

    hf_bin = shutil.which("hyperframes")
    if hf_bin:
        return [hf_bin]
    return None


def _clean_env() -> dict[str, str]:
    """Strip proxy env vars that cause Node undici protocol errors on localhost Chrome/Studio."""
    env = os.environ.copy()
    for key in ("ALL_PROXY", "all_proxy", "NODE_USE_ENV_PROXY"):
        env.pop(key, None)
    return env


def _balanced_caption_html(text: str, lang: str) -> str:
    """Escape caption text and insert a clean <br> to avoid 1-char orphan wraps on 9:16."""
    s = str(text or "").strip()
    if not s:
        return ""
    if lang == "zh":
        # Safe single-line budget in HFKit caption scrim is ~17 CJK chars
        if len(s) <= 17:
            return html.escape(s)
        # Prefer breaking at a natural punctuation mark near the middle
        puncts = [m.end() for m in re.finditer(r"[，、；：,]", s) if 5 <= m.end() <= len(s) - 4]
        if puncts:
            mid = len(s) / 2.0
            cut = min(puncts, key=lambda idx: abs(idx - mid))
            return f"{html.escape(s[:cut])}<br>{html.escape(s[cut:].lstrip())}"
        mid = len(s) // 2
        return f"{html.escape(s[:mid])}<br>{html.escape(s[mid:])}"
    # English: break long lines (> 34 chars) cleanly at word boundary near center
    if len(s) <= 34:
        return html.escape(s)
    words = s.split()
    best_i, best_diff = len(words) // 2, 10**9
    for i in range(1, len(words)):
        l1 = " ".join(words[:i])
        l2 = " ".join(words[i:])
        diff = abs(len(l1) - len(l2))
        if diff < best_diff:
            best_diff, best_i = diff, i
    return f"{html.escape(' '.join(words[:best_i]))}<br>{html.escape(' '.join(words[best_i:]))}"


def _build_captions_html(timeline: dict[str, Any], lang: str) -> str:
    """Generate compositions/g-captions.html synced 1:1 with Vagent's Whisper-aligned timeline."""
    entries: list[tuple[str, float, float, str]] = []
    idx = 1
    for shot in timeline.get("shots", []):
        subs = shot.get("subs") or []
        if subs:
            for sub in subs:
                txt = str(sub.get("text", "")).strip()
                st = float(sub.get("start", shot.get("start", 0.0)))
                en = float(sub.get("end", shot.get("end", st + 1.0)))
                if txt and en > st + 0.05:
                    entries.append((f"gc-{idx:02d}", st, en, _balanced_caption_html(txt, lang)))
                    idx += 1
        else:
            txt = str(shot.get("narration", "")).strip()
            st = float(shot.get("start", 0.0))
            en = float(shot.get("end", st + 1.0))
            if txt and en > st + 0.05:
                entries.append((f"gc-{idx:02d}", st, en, _balanced_caption_html(txt, lang)))
                idx += 1

    # Prevent any overlapping caption cue timestamps
    cleaned: list[tuple[str, float, float, str]] = []
    for i, (cid, st, en, body) in enumerate(entries):
        if i + 1 < len(entries):
            nxt_st = entries[i + 1][1]
            if en > nxt_st - 0.04:
                en = max(st + 0.15, nxt_st - 0.04)
        cleaned.append((cid, round(st, 3), round(en, 3), body))

    divs = "\n".join(
        f'    <div id="{cid}" class="hf-caption-group"><span class="hf-caption-scrim">{body}</span></div>'
        for cid, _, _, body in cleaned
    )
    cues = "\n".join(
        f'        ["#{cid}", {st:.3f}, {en:.3f}],'
        for cid, st, en, _ in cleaned
    )
    return f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; overflow: visible; pointer-events: none; }}
  </style>

  <div id="root" data-composition-id="g-captions" data-width="1080" data-height="1920">
{divs}
  </div>

  <script>
    (function () {{
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});
      window.HFKit.bindCaptions(tl, [
{cues}
      ]);
      window.__timelines["g-captions"] = tl;
    }})();
  </script>
</template>
"""


def _summarize_acts(timeline: dict[str, Any]) -> dict[str, Any]:
    """Group consecutive timeline shots by ``act`` for clean 4-6 scene authoring."""
    acts: list[dict[str, Any]] = []
    for shot in timeline.get("shots", []):
        act_name = str(shot.get("act") or f"shot_{shot.get('id', 0)}")
        if not acts or acts[-1]["act"] != act_name:
            acts.append({
                "index": len(acts) + 1,
                "act": act_name,
                "start": float(shot.get("start", 0.0)),
                "end": float(shot.get("end", 0.0)),
                "shots": [],
            })
        acts[-1]["end"] = float(shot.get("end", acts[-1]["end"]))
        acts[-1]["shots"].append({
            "id": shot.get("id"),
            "start": float(shot.get("start", 0.0)),
            "end": float(shot.get("end", 0.0)),
            "narration": shot.get("narration", ""),
        })
    for a in acts:
        a["duration"] = round(a["end"] - a["start"], 3)
    return {
        "duration": round(float(timeline.get("duration", 0.0)), 3),
        "acts": acts,
    }


def project_dir_for(episode_dir: Path, lang: str = "zh") -> Path:
    return Path(episode_dir).expanduser().resolve() / f"grace_{lang}"


def output_mp4_for(episode_dir: Path, lang: str = "zh") -> Path:
    ep = Path(episode_dir).expanduser().resolve()
    return ep / ("grace_portrait.mp4" if lang == "zh" else f"grace_{lang}_portrait.mp4")


def scaffold_grace_project(episode_dir: Path, lang: str = "zh") -> Path:
    """Create a self-contained ～GRACE HyperFrames project wired to Vagent's TTS voiceover and timeline."""
    ep = Path(episode_dir).expanduser().resolve()
    tl_path = ep / ("timeline.json" if lang == "zh" else f"timeline_{lang}.json")
    wav_path = ep / "build" / ("voice.wav" if lang == "zh" else f"voice_{lang}.wav")
    if not tl_path.is_file():
        raise FileNotFoundError(f"Missing Vagent timeline: {tl_path} (run story.render --stills first)")
    if not wav_path.is_file():
        raise FileNotFoundError(f"Missing Vagent voiceover: {wav_path} (run story.render --stills first)")

    timeline = json.loads(tl_path.read_text(encoding="utf-8"))
    proj = project_dir_for(ep, lang)
    (proj / "assets/sfx").mkdir(parents=True, exist_ok=True)
    (proj / "assets/voice").mkdir(parents=True, exist_ok=True)
    (proj / "compositions").mkdir(parents=True, exist_ok=True)

    # Copy bundled HFKit runtime & SFX (zero network fetches)
    for fname in ("gsap.min.js", "hf-motion-kit.js", "hf-motion-kit.css"):
        shutil.copy2(KIT_DIR / fname, proj / "assets" / fname)
    sfx_src = KIT_DIR / "sfx"
    if sfx_src.is_dir():
        for mp3 in sfx_src.glob("*.mp3"):
            shutil.copy2(mp3, proj / "assets/sfx" / mp3.name)

    shutil.copy2(wav_path, proj / "assets/voice/voice.wav")

    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", f"grace-{ep.name}-{lang}").strip("-").lower() or f"grace-{lang}"
    meta = {"id": slug[:48], "name": f"～GRACE · {ep.name} ({lang})"}
    (proj / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Auto-generate Whisper-synced captions & act timing summary
    (proj / "compositions/g-captions.html").write_text(_build_captions_html(timeline, lang), encoding="utf-8")
    summary = _summarize_acts(timeline)
    (proj / "acts_timing.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return proj


def run_grace_check(project_dir: Path) -> dict[str, Any]:
    """Run ``hyperframes check --json`` in ``project_dir`` and return parsed report."""
    cli = find_hyperframes_cli()
    if not cli:
        raise RuntimeError("HyperFrames CLI not found (install hyperframes or set VAGENT_HYPERFRAMES_CLI)")
    proj = Path(project_dir).expanduser().resolve()
    out_file = proj / "check-out.json"
    proc = subprocess.run(
        [*cli, "check", "--json"],
        cwd=str(proj),
        env=_clean_env(),
        capture_output=True,
        text=True,
    )
    out_file.write_text(proc.stdout or "{}", encoding="utf-8")
    data = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {"ok": False, "stderr": proc.stderr}
    return data


def run_grace_snapshot(project_dir: Path, at_seconds: list[float]) -> subprocess.CompletedProcess:
    cli = find_hyperframes_cli()
    if not cli:
        raise RuntimeError("HyperFrames CLI not found")
    at_arg = ",".join(f"{float(t):.2f}" for t in at_seconds)
    return subprocess.run(
        [*cli, "snapshot", "--at", at_arg],
        cwd=str(Path(project_dir).expanduser().resolve()),
        env=_clean_env(),
        check=True,
    )


def render_grace_video(episode_dir: Path, lang: str = "zh", *, check_first: bool = True) -> Path:
    """Optionally run ``hyperframes check`` and render 1080x1920 MP4 to episode root."""
    cli = find_hyperframes_cli()
    if not cli:
        raise RuntimeError("HyperFrames CLI not found")
    proj = project_dir_for(episode_dir, lang)
    if not (proj / "index.html").is_file():
        raise FileNotFoundError(f"Missing {proj / 'index.html'} — author ～GRACE scenes before rendering")
    if check_first:
        report = run_grace_check(proj)
        if not report.get("ok"):
            raise RuntimeError(f"～GRACE check failed; inspect {proj / 'check-out.json'}")
    out_mp4 = output_mp4_for(episode_dir, lang)
    subprocess.run(
        [*cli, "render", "--output", str(out_mp4)],
        cwd=str(proj),
        env=_clean_env(),
        check=True,
    )
    from robotfilm.robot_story import verify_mp4_output

    summary_path = proj / "acts_timing.json"
    expected_frames: int | None = None
    if summary_path.is_file():
        try:
            dur = float(json.loads(summary_path.read_text(encoding="utf-8")).get("duration") or 0.0)
            if dur > 0.0:
                expected_frames = int(round(dur * 30.0))
        except (ValueError, TypeError, json.JSONDecodeError):
            expected_frames = None
    verify_mp4_output(
        out_mp4,
        expected_frames=expected_frames,
        expected_size=(1080, 1920),
        require_audio=True,
        require_bt709=False,
    )
    return out_mp4


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vagent ～GRACE (HyperFrames + HFKit) engine bridge")
    parser.add_argument("action", choices=["scaffold", "check", "snapshot", "preview", "render"])
    parser.add_argument("episode_dir", help="Path to episode folder under output/")
    parser.add_argument("--lang", default="zh", choices=["zh", "en"])
    parser.add_argument("--at", default="", help="Comma-separated seconds for snapshot")
    parser.add_argument("--skip-check", action="store_true", help="Skip check gate before render")
    parser.add_argument("--stop", action="store_true", help="Stop background preview")
    parser.add_argument("--status", action="store_true", help="Show background preview status")
    args = parser.parse_args(argv)

    ep = Path(args.episode_dir)
    if args.action == "scaffold":
        proj = scaffold_grace_project(ep, lang=args.lang)
        summary = json.loads((proj / "acts_timing.json").read_text(encoding="utf-8"))
        print(f"scaffolded ～GRACE project: {proj}")
        print(f"duration: {summary['duration']}s, acts: {len(summary['acts'])}")
        for a in summary["acts"]:
            print(f"  Act {a['index']} [{a['act']}] {a['start']:.2f}s -> {a['end']:.2f}s ({a['duration']:.2f}s)")
        return 0

    proj = project_dir_for(ep, args.lang)
    if args.action == "check":
        report = run_grace_check(proj)
        print(f"ok: {report.get('ok')}")
        for k in ("lint", "runtime", "layout", "motion", "contrast", "craft", "audio"):
            v = report.get(k) or {}
            errs = len(v.get("errors") or [])
            warns = len(v.get("warnings") or [])
            if isinstance(v.get("issues"), list):
                errs = sum(1 for i in v["issues"] if i.get("severity") == "error")
                warns = sum(1 for i in v["issues"] if i.get("severity") == "warning")
            print(f"  {k:9s}: ok={v.get('ok')} errs={errs} warns={warns}")
        return 0 if report.get("ok") else 1

    if args.action == "snapshot":
        times = [float(x.strip()) for x in args.at.split(",") if x.strip()]
        if not times:
            raise SystemExit("--at is required for snapshot, e.g. --at 5,20,40")
        run_grace_snapshot(proj, times)
        return 0

    if args.action == "preview":
        cli = find_hyperframes_cli()
        if not cli:
            raise RuntimeError("HyperFrames CLI not found")
        flag = "--stop" if args.stop else ("--status" if args.status else "--background")
        subprocess.run([*cli, "preview", flag], cwd=str(proj), env=_clean_env(), check=True)
        return 0

    if args.action == "render":
        out = render_grace_video(ep, lang=args.lang, check_first=not args.skip_check)
        print(f"rendered ～GRACE video: {out}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
