"""End-to-end Portrait (1080x1920) Pure-Dialogue + Full-Screen Manim Renderer.

Pipeline:
  1. Multi-speaker TTS synthesis + Whisper/Kokoro alignment via `story.narrate`
  2. Broadcast -16.0 LUFS voice polish + optional tactile Foley SFX via `vagent.audio.mix`
  3. Full-screen 1080x1920@30fps Manim animation compilation (zero 3D world, zero 3D actors)
  4. Speaker-badged borderless subtitle PNG overlay + optional 1.1s opening cover card -> FFmpeg mux
  5. 6-frame QA contact sheet (`dialogue_qa_grid_<lang>.png`) for visual verification
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from vagent import cache as cachemod
from vagent.audio.mix import mix as mix_audio
from vagent.config import PROJECT, load as load_config
from .storybook import DEFAULT_STAGE_HTML, resolve_storybook_html

W, H = 1080, 1920
FPS = 30
MANIM_BIN = Path(
    os.environ.get("VAGENT_MANIM_BIN")
    or os.environ.get("MANIM_BIN")
    or shutil.which("manim")
    or Path.home() / "manim_project/.venv/bin/manim"
)
STORYBOOK_RENDERER = PROJECT / "three_robot" / "engine" / "render_storybook.mjs"


def _find_node_bin() -> str:
    for cand in ("/opt/homebrew/opt/node@22/bin/node", "/opt/homebrew/bin/node", shutil.which("node") or "node"):
        if cand and Path(cand).exists():
            return str(cand)
    return "node"


def _render_storybook_3d(
    html_path: Path,
    plan_path: Path,
    out_mp4: Path,
    *,
    duration: float,
    lang: str = "zh",
    fps: int = FPS,
    workers: int = 3,
) -> Path:
    """Render a 1080x1920 Three.js 3D Storybook clip via multi-worker headless Chrome CDP."""
    key_raw = html_path.read_bytes() + plan_path.read_bytes() + f"|{duration:.3f}|{fps}|{lang}".encode()
    digest = hashlib.sha256(key_raw).hexdigest()[:12]
    cached = out_mp4.parent / f"story3d_{lang}_{digest}.mp4"
    if cached.exists() and cached.stat().st_size > 10_000:
        return cached
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        _find_node_bin(),
        str(STORYBOOK_RENDERER),
        "--html", str(html_path),
        "--plan", str(plan_path),
        "--out", str(cached),
        "--width", str(W),
        "--height", str(H),
        "--fps", str(fps),
        "--duration", f"{duration:.3f}",
        "--workers", str(workers),
        "--lang", lang,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Three.js Storybook 3D render failed:\n{res.stderr[-2500:]}\n{res.stdout[-1000:]}")
    return cached

_FONT_CANDIDATES_ZH = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/Library/Fonts/NotoSansCJKsc-Bold.otf",
    "/System/Library/Fonts/STHeiti Medium.ttc",
]
_FONT_CANDIDATES_EN = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]


def _pick_font(size: int, lang: str = "zh") -> ImageFont.FreeTypeFont:
    cands = _FONT_CANDIDATES_ZH if lang == "zh" else _FONT_CANDIDATES_EN + _FONT_CANDIDATES_ZH
    for p in cands:
        if Path(p).exists():
            try:
                if p.endswith("PingFang.ttc"):
                    # Index 2 or 3 is Semibold/Medium on macOS PingFang.ttc
                    for idx in (3, 2, 0):
                        try:
                            return ImageFont.truetype(p, size=size, index=idx)
                        except Exception:
                            continue
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _hex_to_rgb(hx: str) -> tuple[int, int, int]:
    s = hx.strip().lstrip("#")
    if len(s) != 6:
        return (255, 209, 102)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_w: int, lang: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    dummy = ImageDraw.Draw(Image.new("RGBA", (10, 10)))

    def _tw(s: str) -> float:
        box = dummy.textbbox((0, 0), s, font=font)
        return float(box[2] - box[0])

    if _tw(text) <= max_w:
        return [text]

    if lang == "en":
        words = text.split()
        lines: list[str] = []
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip()
            if _tw(cand) <= max_w or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines[:3]

    # Chinese: prefer jieba word boundaries to avoid awkward mid-word wraps
    try:
        import jieba  # type: ignore
        tokens = list(jieba.cut(text))
    except Exception:
        tokens = list(text)
    lines = []
    cur = ""
    for tok in tokens:
        cand = cur + tok
        if _tw(cand) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur.strip())
            cur = tok.lstrip()
    if cur.strip():
        lines.append(cur.strip())
    return lines[:3]


def _render_subtitle_png(
    text: str,
    speaker_label: str,
    speaker_color: str,
    out_path: Path,
    *,
    lang: str = "zh",
) -> None:
    """Render crisp speaker-badged borderless subtitle PNG (1080x360 band placed at bottom safe zone)."""
    band_h = 360
    img = Image.new("RGBA", (W, band_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    col_rgb = _hex_to_rgb(speaker_color)
    badge_font = _pick_font(28, lang)
    sub_font = _pick_font(48 if lang == "zh" else 44, lang)

    # Top speaker badge pill (minimalist colored tag, NO dark box behind the subtitle text!)
    y_cursor = 18
    if speaker_label:
        tb = draw.textbbox((0, 0), speaker_label, font=badge_font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        pad_x, pad_y = 22, 9
        pw, ph = tw + pad_x * 2, th + pad_y * 2
        px0 = (W - pw) // 2
        py0 = y_cursor
        draw.rounded_rectangle(
            [px0, py0, px0 + pw, py0 + ph],
            radius=ph // 2,
            fill=(col_rgb[0] // 5, col_rgb[1] // 5, col_rgb[2] // 5, 215),
            outline=(*col_rgb, 235),
            width=2,
        )
        draw.text((px0 + pad_x - tb[0], py0 + pad_y - tb[1]), speaker_label, font=badge_font, fill=(*col_rgb, 255))
        y_cursor += ph + 20

    # Clean borderless white text with subtle dark drop-shadow/stroke for crisp readability
    lines = _wrap_text(text, sub_font, max_w=920, lang=lang)
    line_gap = 16
    for line in lines:
        tb = draw.textbbox((0, 0), line, font=sub_font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        tx = (W - tw) // 2 - tb[0]
        ty = y_cursor - tb[1]
        draw.text(
            (tx, ty),
            line,
            font=sub_font,
            fill=(246, 249, 255, 255),
            stroke_width=4,
            stroke_fill=(5, 9, 18, 235),
        )
        y_cursor += th + line_gap

    img.save(out_path)


def _render_cover_png(storyboard: dict[str, Any], out_path: Path, *, lang: str = "zh") -> None:
    """Render clean full-screen golden opening title overlay (shown for ~1.0s then fades out)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Subtle radial scrim behind title so opening pops cleanly
    draw.rectangle([0, 0, W, H], fill=(6, 10, 22, 165))

    kicker = str(storyboard.get("cover_kicker_en" if lang == "en" else "cover_kicker") or "").strip()
    title = str(storyboard.get("cover_title_en" if lang == "en" else "cover_title") or storyboard.get("title") or "").strip()
    subtitle = str(storyboard.get("cover_subtitle_en" if lang == "en" else "cover_subtitle") or "").strip()

    k_font = _pick_font(28, lang)
    t_font = _pick_font(76 if lang == "zh" else 68, lang)
    s_font = _pick_font(36, lang)

    y = 740
    if kicker:
        kb = draw.textbbox((0, 0), kicker, font=k_font)
        kw, kh = kb[2] - kb[0], kb[3] - kb[1]
        pw, ph = kw + 48, kh + 22
        px0 = (W - pw) // 2
        draw.rounded_rectangle([px0, y, px0 + pw, y + ph], radius=ph // 2, fill=(22, 20, 14, 210), outline=(255, 209, 102, 220), width=2)
        draw.text((px0 + 24 - kb[0], y + 11 - kb[1]), kicker, font=k_font, fill=(255, 209, 102, 255))
        y += ph + 44

    raw_lines = title.splitlines() if "\n" in title else _wrap_text(title, t_font, max_w=880, lang=lang)
    for ln in raw_lines[:3]:
        tb = draw.textbbox((0, 0), ln, font=t_font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        tx = (W - tw) // 2 - tb[0]
        ty = y - tb[1]
        draw.text((tx, ty), ln, font=t_font, fill=(255, 214, 108, 255), stroke_width=4, stroke_fill=(8, 12, 24, 240))
        y += th + 24

    if subtitle:
        y += 18
        for ln in _wrap_text(subtitle, s_font, max_w=840, lang=lang)[:2]:
            sb = draw.textbbox((0, 0), ln, font=s_font)
            tw, th = sb[2] - sb[0], sb[3] - sb[1]
            draw.text(((W - tw) // 2 - sb[0], y - sb[1]), ln, font=s_font, fill=(228, 236, 250, 240), stroke_width=3, stroke_fill=(6, 10, 20, 220))
            y += th + 14

    img.save(out_path)


def _compile_manim_portrait(
    script_path: Path,
    scene_name: str,
    out_mov: Path,
    *,
    extra_hash: bytes = b"",
    extra_env: dict[str, str] | None = None,
) -> Path:
    """Compile a 1080x1920@30fps opaque Manim scene into MP4/MOV with hash-based caching."""
    script_hash = hashlib.sha256(script_path.read_bytes() + b"|" + extra_hash).hexdigest()[:12]
    cached = out_mov.parent / f"{scene_name}_{script_hash}.mp4"
    if cached.exists() and cached.stat().st_size > 10_000:
        return cached
    out_mov.parent.mkdir(parents=True, exist_ok=True)
    media_dir = out_mov.parent / "_manim_media"
    env = dict(os.environ)
    pp = env.get("PYTHONPATH", "")
    extra_pp = f"{PROJECT}:{PROJECT / 'src'}"
    env["PYTHONPATH"] = f"{extra_pp}:{pp}" if pp else extra_pp
    if extra_env:
        env.update(extra_env)

    cmd = [
        str(MANIM_BIN),
        "render",
        "--resolution", f"{W},{H}",
        "--fps", str(FPS),
        "--media_dir", str(media_dir),
        "--format", "mp4",
        str(script_path),
        scene_name,
    ]
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Manim compile failed ({script_path.name}):\n{res.stderr[-2500:]}")

    found = sorted(media_dir.rglob(f"{scene_name}.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not found:
        raise RuntimeError(f"Manim rendered no output for {scene_name} under {media_dir}")
    shutil.copy2(found[0], cached)
    return cached


def _has_videotoolbox() -> bool:
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=4)
        return r.returncode == 0 and "h264_videotoolbox" in (r.stdout or "")
    except Exception:
        return False


def _build_qa_grid(mp4_path: Path, duration: float, out_grid: Path) -> Path:
    """Extract 6 evenly spaced frames from the final MP4 and stitch a 3x2 visual QA contact sheet."""
    times = [
        min(0.25, max(0.05, duration * 0.02)),
        duration * 0.18,
        duration * 0.36,
        duration * 0.56,
        duration * 0.76,
        max(0.1, duration - 0.8),
    ]
    cw, ch = 360, 640
    grid = Image.new("RGB", (cw * 3, ch * 2), (8, 12, 24))
    font = _pick_font(22, "en")
    with tempfile.TemporaryDirectory(prefix="vagent_dlg_qa_") as tmp:
        for idx, ts in enumerate(times):
            fp = Path(tmp) / f"f{idx}.png"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-ss", f"{ts:.3f}", "-i", str(mp4_path), "-frames:v", "1", str(fp)],
                check=True,
            )
            if fp.exists():
                im = Image.open(fp).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
                dr = ImageDraw.Draw(im)
                dr.rectangle([0, 0, 120, 34], fill=(6, 10, 20))
                dr.text((10, 5), f"{ts:5.2f}s", font=font, fill=(255, 209, 102))
                grid.paste(im, ((idx % 3) * cw, (idx // 3) * ch))
    out_grid.parent.mkdir(parents=True, exist_ok=True)
    grid.save(out_grid)
    return out_grid


def render_dialogue_episode(
    folder: Path,
    *,
    lang: str = "zh",
    scene_name: str = "DialogueFullScene",
    skip_tts: bool = False,
    show_cover: bool = True,
    mode: str = "auto",
    workers: int | None = None,
) -> dict[str, Any]:
    """Synthesize multi-speaker dialogue audio, render Route B 3D Storybook + Manim (or Pure Manim), burn speaker subtitles, and mux final MP4."""
    folder = folder.resolve()
    sb_path = folder / "storyboard.json"
    if not sb_path.exists():
        raise FileNotFoundError(f"Missing storyboard.json in {folder}")
    storyboard = json.loads(sb_path.read_text(encoding="utf-8"))

    # Import story.narrate lazily (ensure PROJECT root is on sys.path)
    import sys
    if str(PROJECT) not in sys.path:
        sys.path.insert(0, str(PROJECT))
    from story import narrate as narrate_mod

    cfg = load_config()
    build_dir = folder / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    tag = "" if lang == "zh" else f"_{lang}"
    voice_wav = build_dir / f"voice{tag}.wav"
    tl_path = folder / f"timeline{tag}.json"

    # 1. Multi-speaker TTS & alignment
    if not (skip_tts and voice_wav.exists() and tl_path.exists()):
        script_ref = storyboard.get("script")
        if lang == "zh" and script_ref:
            sp = Path(script_ref)
            if not sp.is_absolute():
                sp = PROJECT / sp
            if sp.exists():
                narrate_mod.check_script(storyboard, sp.read_text(encoding="utf-8"))

        alignment: list[dict[str, Any]] = []
        audio, tl = narrate_mod.narrate(storyboard, cfg, lang=lang, alignment_out=alignment)
        spoken = tl.pop("_spoken", [])
        narrate_mod.save(audio, voice_wav)
        tl_path.write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
        (folder / f"alignment{tag}.json").write_text(json.dumps(alignment, ensure_ascii=False, indent=2), encoding="utf-8")

        listen_cache = cachemod.Cache(cfg["paths"]["cache"], f"listen/{lang}")
        flagged = narrate_mod.listen(spoken, lang, alignment=alignment, cache=listen_cache)
        qa_lines = ["# 配音回听（双角色分声线比对）", ""]
        if not flagged:
            qa_lines.append("✅ 每一句发音与音高都稳定一致，没有听出读错、漏字或尾音上漂。")
        else:
            for item in flagged:
                qa_lines.append(f"- 🟡 原文“{item['text']}” / 听到“{item['heard']}”（差异 {int(item['error'] * 100)}%）")
        (folder / f"qa{tag}.md").write_text("\n".join(qa_lines) + "\n", encoding="utf-8")
    else:
        tl = json.loads(tl_path.read_text(encoding="utf-8"))

    duration = float(tl["duration"])

    # 2. Broadcast -16.0 LUFS mix + subtle act transition Foley (zero auto BGM)
    sfx_events: list[tuple[float, str, float]] = []
    seen_acts: set[str] = set()
    for s in tl.get("shots") or []:
        act = str(s.get("act") or "")
        if act and act not in seen_acts:
            seen_acts.add(act)
            if len(seen_acts) > 1:
                sfx_events.append((max(0.05, float(s.get("start", 0.0))), "whoosh-short", 0.22))
    mix_work = build_dir / f"mix_dialogue{tag}"
    mix_work.mkdir(parents=True, exist_ok=True)
    mix_wav, _mix_stats = mix_audio(
        voice_wav,
        duration,
        seed=42,
        work=mix_work,
        music=False,
        sfx_events=sfx_events,
        broadcast_polish=True,
        room_tone=False,
    )

    # 3. Compile visual layers (Pure Manim OR Route B Hybrid Three.js 3D Storybook + Manim Explanation!)
    sb_spec = storyboard.get("storybook_3d") if isinstance(storyboard.get("storybook_3d"), dict) else {}
    story3d_html = resolve_storybook_html(folder, storyboard)
    hybrid_split_shot = storyboard.get("hybrid_split_shot")
    if hybrid_split_shot is None and sb_spec:
        hybrid_split_shot = sb_spec.get("split_shot")

    if mode == "manim":
        use_hybrid = False
    elif mode == "hybrid":
        if story3d_html is None and DEFAULT_STAGE_HTML.is_file():
            story3d_html = DEFAULT_STAGE_HTML
        if hybrid_split_shot is None:
            all_shots = tl.get("shots") or []
            if len(all_shots) >= 2:
                hybrid_split_shot = int(all_shots[len(all_shots) // 2].get("id", 2))
        use_hybrid = (story3d_html is not None and hybrid_split_shot is not None)
    else:
        use_hybrid = (story3d_html is not None and hybrid_split_shot is not None)

    story3d_mp4: Path | None = None
    split_t: float | None = None
    xfade_d = float(sb_spec.get("xfade_s", 0.65)) if sb_spec else 0.65
    eff_workers = max(1, int(workers if workers is not None else sb_spec.get("workers", 3)))

    if use_hybrid and story3d_html is not None and hybrid_split_shot is not None:
        split_shot = next((s for s in tl.get("shots") or [] if int(s.get("id", -1)) == int(hybrid_split_shot)), None)
        if split_shot is not None:
            raw_split = float(split_shot.get("start", 0.0))
            if 0.4 < raw_split < max(0.5, duration - 0.5):
                split_t = raw_split
                xfade_d = max(0.15, min(xfade_d, split_t * 0.45, (duration - split_t) * 0.45))
                story3d_dur = min(duration, split_t + xfade_d)
                # Write merged storybook plan so declarative `storybook_stage.html` always receives `storybook_3d` + `hybrid_split_shot`
                merged_plan = dict(tl)
                merged_plan["hybrid_split_shot"] = int(hybrid_split_shot)
                merged_plan["storybook_3d"] = sb_spec
                story_plan_path = build_dir / f"storybook_plan{tag}.json"
                story_plan_path.write_text(json.dumps(merged_plan, ensure_ascii=False, indent=2), encoding="utf-8")
                story3d_mp4 = _render_storybook_3d(
                    story3d_html,
                    story_plan_path,
                    build_dir / "storybook_3d" / f"story3d{tag}.mp4",
                    duration=story3d_dur,
                    lang=lang,
                    fps=FPS,
                    workers=eff_workers,
                )

    manim_script = folder / f"dialogue_manim_{lang}.py"
    if not manim_script.exists():
        from .parser import _starter_manim_script
        manim_script.write_text(_starter_manim_script(lang), encoding="utf-8")

    manim_env = {
        "VAGENT_DIALOGUE_MODE": "hybrid" if (story3d_mp4 is not None and split_t is not None) else "manim",
        "VAGENT_DIALOGUE_SPLIT_SHOT": str(int(hybrid_split_shot)) if (story3d_mp4 is not None and hybrid_split_shot is not None) else "",
    }
    manim_hash_extra = tl_path.read_bytes() + f"|{manim_env['VAGENT_DIALOGUE_MODE']}|{manim_env['VAGENT_DIALOGUE_SPLIT_SHOT']}".encode()
    manim_mp4 = _compile_manim_portrait(
        manim_script,
        scene_name,
        build_dir / "manim_dialogue" / f"scene{tag}.mp4",
        extra_hash=manim_hash_extra,
        extra_env=manim_env,
    )

    # 4. Generate speaker-badged borderless subtitle PNGs + optional opening cover
    cast = tl.get("cast") or storyboard.get("cast") or {}
    sub_cues: list[dict[str, Any]] = []
    for shot in tl.get("shots") or []:
        spk = str(shot.get("speaker") or "")
        for sub in shot.get("subs") or []:
            txt_s = str(sub.get("text") or "").strip()
            if txt_s:
                sub_cues.append({
                    "text": txt_s,
                    "start": max(0.0, float(sub.get("start", 0.0))),
                    "end": min(duration, float(sub.get("end", duration))),
                    "speaker": str(sub.get("speaker") or spk),
                })

    out_name = "dialogue_portrait.mp4" if lang == "zh" else f"dialogue_{lang}_portrait.mp4"
    out_mp4 = folder / out_name

    with tempfile.TemporaryDirectory(prefix="vagent_dlg_subs_") as tmp_s:
        tmp_dir = Path(tmp_s)
        if story3d_mp4 is not None and split_t is not None:
            # Hybrid mode: [0:v] = Three.js 3D Storybook (0 -> split_t + xfade_d),
            #              [1:v] = Manim Explanation (local 0 -> duration - split_t),
            #              [2:a] = Broadcast mixed audio
            ff_inputs = ["-i", str(story3d_mp4), "-i", str(manim_mp4), "-i", str(mix_wav)]
            audio_map = "2:a"
            filter_parts: list[str] = [
                f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=#070C18,fps={FPS},format=yuv420p,settb=AVTB,setpts=PTS-STARTPTS[v3d]",
                f"[1:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=#070C18,fps={FPS},format=yuv420p,settb=AVTB,setpts=PTS-STARTPTS[vmn]",
                f"[v3d][vmn]xfade=transition=fade:duration={xfade_d:.3f}:offset={split_t:.3f},format=rgba[base]",
            ]
            inp_idx = 3
        else:
            ff_inputs = ["-i", str(manim_mp4), "-i", str(mix_wav)]
            audio_map = "1:a"
            filter_parts = [
                f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=#070C18,fps={FPS},format=rgba[base]"
            ]
            inp_idx = 2
        cur_label = "base"

        # Optional 1.05s opening title card
        if show_cover and (storyboard.get("cover_title") or storyboard.get("title")):
            cov_png = tmp_dir / "cover.png"
            _render_cover_png(storyboard, cov_png, lang=lang)
            ff_inputs += ["-loop", "1", "-t", f"{min(1.4, duration):.3f}", "-i", str(cov_png)]
            filter_parts.append(
                f"[{inp_idx}:v]format=rgba,fade=t=out:st=0.80:d=0.40:alpha=1[cov];"
                f"[{cur_label}][cov]overlay=0:0:enable='lte(t,1.22)'[v_cov]"
            )
            cur_label = "v_cov"
            inp_idx += 1

        # Speaker-badged borderless subtitles at bottom safe zone (y = 1480)
        sub_y = 1480
        for idx, cue in enumerate(sub_cues):
            spk = cue["speaker"]
            info = cast.get(spk) or {}
            hide_badge = bool(info.get("hide_badge", spk == "narrator"))
            spk_label = "" if hide_badge else str(info.get("label_en" if lang == "en" else "label", spk))
            spk_color = str(info.get("color", "#FFD166"))
            png_path = tmp_dir / f"sub_{idx:03d}.png"
            _render_subtitle_png(cue["text"], spk_label, spk_color, png_path, lang=lang)
            ff_inputs += ["-i", str(png_path)]
            t0, t1 = cue["start"], max(cue["start"] + 0.08, cue["end"])
            next_label = f"v_s{idx}"
            filter_parts.append(
                f"[{cur_label}][{inp_idx}:v]overlay=0:{sub_y}:enable='between(t,{t0:.3f},{t1:.3f})'[{next_label}]"
            )
            cur_label = next_label
            inp_idx += 1

        # Smooth 0.55s cinema fade-out at tail
        fade_st = max(0.0, duration - 0.55)
        filter_parts.append(f"[{cur_label}]fade=t=out:st={fade_st:.3f}:d=0.55,format=yuv420p[vout]")

        codec_attempts = (
            [["-c:v", "h264_videotoolbox", "-b:v", "9M"], ["-c:v", "libx264", "-crf", "18", "-preset", "fast"]]
            if _has_videotoolbox()
            else [["-c:v", "libx264", "-crf", "18", "-preset", "fast"]]
        )
        last_err = ""
        for vcodec in codec_attempts:
            cmd = [
                "ffmpeg", "-v", "error", "-y",
                *ff_inputs,
                "-filter_complex", ";".join(filter_parts),
                "-map", "[vout]",
                "-map", audio_map,
                *vcodec,
                "-pix_fmt", "yuv420p",
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-t", f"{duration:.3f}",
                "-movflags", "+faststart",
                str(out_mp4),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0:
                last_err = ""
                break
            last_err = res.stderr
        if last_err:
            raise RuntimeError(f"FFmpeg dialogue mux failed:\n{last_err[-2500:]}")

    # 5. QA contact sheet
    qa_grid = _build_qa_grid(out_mp4, duration, build_dir / f"dialogue_qa_grid{tag}.png")

    return {
        "video": str(out_mp4),
        "lang": lang,
        "mode": "hybrid" if story3d_mp4 is not None else "manim",
        "duration": duration,
        "split_t": split_t,
        "sub_cues": len(sub_cues),
        "qa_grid": str(qa_grid),
        "manim_mp4": str(manim_mp4),
        "story3d_mp4": str(story3d_mp4) if story3d_mp4 is not None else None,
        "storybook_html": str(story3d_html) if story3d_mp4 is not None else None,
    }
