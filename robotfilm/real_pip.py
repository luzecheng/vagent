"""Compose the content film with a real presenter and full or selective MuseTalk lip sync."""
from __future__ import annotations

from bisect import bisect_right
from collections import deque
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .real_pip_assets import DEFAULT_PACK_NAME, resolve_lab_dir, resolve_pack_dir

FPS = 25
CREAM = (255, 249, 229)
GOLD = (255, 203, 96)


def _closure_times(timeline):
    """Return only obvious b/p/m candidates. Sentence word offsets are relative to the take."""
    from pypinyin import Style, lazy_pinyin
    from vagent.tts.base import SR

    offset = float(timeline.get("voice_offset", 0))
    times = []
    for take in timeline.get("sentences", []):
        if "start_sample" not in take:
            continue
        start = take["start_sample"]/SR - offset
        for unit in take.get("units", []):
            token = str(unit.get("text", "")).strip()
            if re.fullmatch(r"[一-鿿]", token):
                initial = lazy_pinyin(token, style=Style.INITIALS)[0]
            else:
                initial = token[:1].lower()
            if initial in {"b", "p", "m"} and "start" in unit:
                times.append(start + float(unit["start"]))
    return sorted(times)


def cue_list(timeline):
    result = []
    for shot in timeline["shots"]:
        if shot.get("_clipped_subtitle_gap"):
            continue
        subs = shot.get("subs") or [dict(start=shot["start"], end=shot.get("voice_end", shot["end"]),
                                        text=shot.get("narration", ""))]
        for index, sub in enumerate(subs, 1):
            if sub["end"] > sub["start"]:
                number = sub.get("_real_pip_index", index)
                result.append(dict(id=f"{shot['id']}.{number}", start=float(sub["start"]),
                                   end=float(sub["end"]), text=str(sub["text"]).strip()))
    times = _closure_times(timeline)
    for cue in result:
        cue["closures"] = [t for t in times if cue["start"] <= t < cue["end"]]
    return sorted(result, key=lambda row: row["start"])


def selected_ids(values, lang, cues, *, clipped=False):
    """Accept a shot ID, or shot.subtitle (1-based). A clip may omit configured cues."""
    if isinstance(values, dict):
        values = values.get(lang, [])
    if not isinstance(values, (tuple, list)):
        raise ValueError("REAL_PIP hide/repair must be lists of shot IDs or 'shot.subtitle' IDs")
    ids = {c["id"] for c in cues}
    selected = set()
    for value in values:
        key = str(value)
        hits = {s for s in ids if s == key or s.startswith(key + ".")}
        if not hits and not clipped:
            raise ValueError(f"Unknown REAL_PIP cue {key!r} ({lang})")
        selected.update(hits)
    return sorted(selected)


def check_pack(pack):
    from .real_pip_match import _segment

    start, end, _ = _segment(pack)
    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("pack_id") == DEFAULT_PACK_NAME and (start, end, manifest["total_frames"]) != (790, 1168, 1168):
        raise ValueError("Unexpected presenter_46s_v1 timeline")
    return np.load(pack / "circle_crops_25fps.npy", allow_pickle=False), (start, end)


def _repair_jobs(lip_sync, frames, spans, repair_ids):
    if lip_sync == "musetalk":
        # Include the opening, pauses and tail, even on clips with no subtitle cues.
        return [dict(start_frame=0, source_frames=frames)]
    repairs = []
    for span in spans:
        if span["mode"] == "repair":
            a, b = span["start_frame"], span["end_frame"]
            if span["id"] not in repair_ids or not 0 <= a < b <= len(frames) or -1 in frames[a:b]:
                raise ValueError("Unexpected or invalid MuseTalk repair interval")
            if repairs and repairs[-1]["start_frame"] + len(repairs[-1]["source_frames"]) == a:
                repairs[-1]["source_frames"].extend(frames[a:b])
            else:
                repairs.append(dict(start_frame=a, source_frames=frames[a:b]))
    return repairs


def prepare(folder, timeline, beats, lang, voice, *, clipped=False):
    from .real_pip_match import plan_presenter

    engine = timeline.get("tts_engine")
    if lang == "en" and isinstance(engine, dict) and engine.get("provider") == "personal_clone":
        raise ValueError("旧英文轨使用了本人克隆声。请先用本地 Kokoro 重新生成英文音轨。")
    config = getattr(beats, "REAL_PIP", {}) or {}
    presence = config.get("presence", "cutaways")
    if isinstance(presence, dict):
        presence = presence.get(lang, "cutaways")
    if presence not in ("always", "off", "cutaways"):
        raise ValueError(f"Unsupported REAL_PIP presence for {lang}: {presence}")
    cues = cue_list(timeline)
    n = math.ceil(timeline["duration"] * FPS)
    if n < 1:
        raise ValueError("Presenter layout needs a positive duration")
    hide, repair = [], []
    if presence == "off":
        # Content-only editions should render on machines without the camera, models or clone.
        lip_sync = "off"
        pack, name, crops, bounds = None, None, None, ()
        plan = dict(frames=[-1] * n, spans=[], cutaways=[])
    else:
        # Projects predating lip_sync only request MuseTalk for explicit repair IDs.
        lip_sync = config.get("lip_sync", "repair")
        if isinstance(lip_sync, dict):
            lip_sync = lip_sync.get(lang, "repair")
        if lip_sync == "musetalk":
            if presence != "always":
                raise ValueError("REAL_PIP lip_sync='musetalk' requires presence='always'")
            # Penalize camera changes during speech. The job itself spans the whole film.
            repair = [c["id"] for c in cues if max(0, round(c["start"] * FPS)) < min(n, round(c["end"] * FPS))]
        elif lip_sync == "repair":
            repair = selected_ids(config.get("repair", []), lang, cues, clipped=clipped)
            if not repair:
                lip_sync = "off"
        elif lip_sync != "off":
            raise ValueError(f"Unsupported REAL_PIP lip_sync for {lang}: {lip_sync}")
        lab = resolve_lab_dir()
        pack, name = resolve_pack_dir(config.get("pack", DEFAULT_PACK_NAME), lab)
        crops, bounds = check_pack(pack)
        if presence == "cutaways":
            hide = selected_ids(config.get("hide", []), lang, cues, clipped=clipped)
        plan = plan_presenter(pack, voice, cues, fps=FPS, total_frames=n, hide_ids=hide,
                              repair_ids=repair, continuous=presence == "always")
    frames = [int(f) for f in plan["frames"]]
    if len(frames) != n or any(f != -1 and not bounds[0] <= f < bounds[1] for f in frames):
        raise ValueError("Presenter frame outside the locked take")
    if presence == "always" and -1 in frames:
        raise ValueError("Always-visible presenter is missing from at least one output frame")
    if presence == "cutaways" and frames.count(-1) > n // 10:
        raise ValueError("Real presenter must be visible in at least 90% of all output frames")
    repairs = _repair_jobs(lip_sync, frames, plan["spans"], repair)
    plan.update(frames=frames, cues=cues, presence=presence, pack=name, segment=list(bounds), fps=FPS,
                lip_sync=lip_sync, planned_musetalk_frames=sum(len(j["source_frames"]) for j in repairs),
                background=config.get("background"), caption_shade=bool(config.get("caption_shade", True)),
                hide_ids=hide, repair_ids=repair, visible_frames=sum(f >= 0 for f in frames))
    work = Path(folder) / "build" / f"real_pip_{lang}"
    work.mkdir(parents=True, exist_ok=True)
    (work / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan, crops, pack, repairs, work


def run_repairs(pack, repairs, voice, dest):
    """Generate crops for just the requested frames, never launch a model for ordinary playback."""
    if not repairs:
        return {}
    lab = resolve_lab_dir()
    request = dest / "job.json"
    request.write_text(json.dumps(dict(lab=str(lab), pack=str(pack.resolve()),
                                       audio=str(voice.resolve()), fps=FPS, repairs=repairs)))
    try:
        subprocess.run([str(lab / ".venv/bin/python"), "-B", str(Path(__file__).with_name("real_pip_repair.py")),
                        str(request)], check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"MuseTalk inference failed. Original project retained. {exc}") from exc
    paths = {s["start_frame"] + j: dest / f"{s['start_frame']+j}.png"
             for s in repairs for j in range(len(s["source_frames"]))}
    if not all(p.is_file() for p in paths.values()):
        raise RuntimeError("Incomplete MuseTalk repair. Original project retained.")
    return paths


@lru_cache(maxsize=64)
def _font(size):
    for path, index in [("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
                        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2),
                        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0)]:
        if Path(path).exists():
            return ImageFont.truetype(path, size, index)
    return ImageFont.load_default(size=size)


@lru_cache(maxsize=128)
def _label(text, w, h, size, centered):
    words = re.findall(r"[A-Za-z0-9]+(?:['.-][A-Za-z0-9]+)*|.", text.replace("\n", " "))
    for px in range(size, 9, -2):
        font = _font(px)
        lines = [""]
        for word in words:
            if lines[-1] and font.getlength(lines[-1] + word) > w-10:
                lines.append("")
            lines[-1] = (lines[-1] + word).lstrip()
        if (len(lines) <= 3 and len(lines)*px*1.32 <= h
                and max(font.getlength(line) for line in lines) <= w-10):
            break
    else:
        raise ValueError(f"Split this subtitle to fit the portrait: {text}")
    # Balance wrapped words, keeping punctuation on the preceding line.
    for row in range(len(lines)-1, 0, -1):
        left, right = lines[row-1].rstrip(), lines[row].strip()
        options = [(left, right)]
        for cut in range(1, len(left)):
            if all(ch.isascii() and not ch.isspace() for ch in left[cut-1:cut+1]):
                continue
            a = left[:cut].strip()
            b = (left[cut:].strip() + (" " if right[:1].isascii() else "") + right).strip()
            if a and b and b[0] not in "，。！？、,.!?" and font.getlength(b) <= w-10:
                options.append((a, b))
        def imbalance(pair):
            a, b = pair
            orphan = b[:1] in "，。！？、,.!?"
            phrase_end = a.endswith(("，", "。", "！", "？", "、"))
            return abs(font.getlength(a)-font.getlength(b)) + w*orphan - w*.55*phrase_end
        lines[row-1], lines[row] = min(options, key=imbalance)
    tile = Image.new("RGBA", (w, h))
    draw = ImageDraw.Draw(tile)
    for j, line in enumerate(lines):
        y = h/2 + (j-(len(lines)-1)/2)*px*1.32
        draw.text((w/2 if centered else 4, y), line.rstrip(), font=font,
                  anchor="mm" if centered else "lm", fill=CREAM, stroke_width=int(px >= 54))
    return tile


def content_info(overlay):
    if not overlay or not overlay.get("video") or not Path(overlay["video"]).is_file():
        raise FileNotFoundError("real_pip requires the main content video. Check the episode's SKY_OVERLAY.")
    meta = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,duration", "-of", "json", str(overlay["video"])]))
    return meta["streams"][0]


class Layout:
    """One coordinate system for both the 540 px preview and 1080 px master."""

    def __init__(self, w, h, timeline, plan, crops, pack, overlay, clip_start):
        self.w, self.h = w, h
        self.plan, self.crops, self.pack = plan, crops, pack
        self.starts = [round(item["start"] * FPS) for item in plan["cues"]]
        # Keep captions still when a short cutaway falls inside a line.
        self.beside = [any(f >= 0 for f in plan["frames"][max(0, start):round(cue["end"] * FPS)])
                       for start, cue in zip(self.starts, plan["cues"])]
        info = content_info(overlay)
        self.video = str(overlay["video"])
        self.offset = max(0., clip_start + float(overlay.get("start_offset", 0)))
        self.alpha = float(overlay.get("alpha", 1))
        self.full = info["height"] / info["width"] >= 1.4
        limit = 1920 if self.full else 1240
        factor = min(w/info["width"], self.u(limit)/info["height"])
        self.sw, self.sh = round(info["width"]*factor), round(info["height"]*factor)
        self.x = (w-self.sw)//2
        self.y = (h-self.sh)//2 if self.full else self.u(685)-self.sh//2
        # Custom portrait artwork already fills the canvas, including its own scenery.
        self.lake = not self.full and plan.get("background") == "alpine_lake"
        self.clock_start = clip_start
        self.base = Image.new("RGB", (w, h), (15, 36, 54))
        self.d = self.u(302)
        self.mask = Image.new("L", (self.d*3, self.d*3))
        ImageDraw.Draw(self.mask).ellipse((0, 0, self.d*3-1, self.d*3-1), fill=255)
        self.mask = self.mask.resize((self.d, self.d), Image.Resampling.LANCZOS)
        title = str((timeline.get("cover") or {}).get("title") or "")
        self.heading = None
        if title and self.y >= self.u(360):
            self.heading = _label(title, self.u(924), self.u(212), self.u(73), True)
            if self.lake:
                self.heading_mask = self.heading.getchannel("A")
        # Portrait content gets a translucent lower third to keep subtitles readable.
        self.shade = Image.new("RGBA", (w, self.u(740)), (7, 22, 37, 0))
        self.shade.putalpha(Image.fromarray(np.minimum(230, np.arange(self.shade.height)[:, None] *
                                                      230/self.u(234)).astype("uint8")).resize(self.shade.size))

    def u(self, n):
        return round(n * self.w / 1080)

    def decode(self, at, count):
        """Decode once for a full render. Extract a single frame per preflight sample."""
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "2", "-ss", str(self.offset+at/FPS),
               "-i", self.video, "-an", "-filter_threads", "2", "-vf",
               f"fps={FPS},scale={self.sw}:{self.sh}:flags=lanczos,format=rgba,tpad=stop_mode=clone:stop_duration=1",
               "-frames:v", str(count), "-f", "rawvideo", "-"]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
            try:
                for _ in range(count):
                    data = proc.stdout.read(self.sw*self.sh*4)
                    if len(data) != self.sw*self.sh*4:
                        raise ValueError("Main content ends early. Check timeline and overlay duration.")
                    yield Image.frombytes("RGBA", (self.sw, self.sh), data)
            finally:
                proc.stdout.close()
            if proc.wait():
                raise RuntimeError("Content decoder failed")

    def compose(self, index, content, repaired):
        if self.lake:
            from .real_pip_lake import paint
            pic = paint(self.clock_start + index / FPS)
            if pic.size != (self.w, self.h):
                pic = pic.resize((self.w, self.h), Image.Resampling.LANCZOS)
        else:
            pic = self.base.copy()
        if self.heading is not None:
            x, y = self.u(78), self.u(126)
            if self.lake:
                # The illustrated heading crosses moving clouds. Keep a shadow and red brush stroke.
                pic.paste((8, 29, 45), (x + self.u(2), y + self.u(4)), self.heading_mask)
                bounds = self.heading_mask.getbbox()
                if bounds:
                    left, _, right, bottom = bounds
                    elapsed = self.clock_start + index / FPS
                    amount = min(1., (elapsed + .12) / .63)
                    reach = round((right-left) * amount**2 * (3 - 2*amount))
                    a, b, baseline = x+left, x+left+reach, y+bottom+self.u(22)
                    ImageDraw.Draw(pic).polygon(
                        [(a, baseline), (b, baseline-self.u(8)), (b+self.u(6), baseline+self.u(6)),
                         (a+self.u(4), baseline+self.u(15))], fill=(252, 98, 65))
            pic.paste(self.heading, (x, y), self.heading)
        if self.alpha != 1:
            content.putalpha(content.getchannel("A").point(lambda x: x*self.alpha))
        pic.paste(content, (self.x, self.y), content)
        if self.full and self.plan.get("caption_shade", True):
            pic.paste(self.shade, (0, self.h-self.shade.height), self.shade)
        draw = ImageDraw.Draw(pic)
        src = self.plan["frames"][index]
        visible = src >= 0
        if visible:
            if index in repaired:
                with Image.open(repaired[index]) as image:
                    head = image.convert("RGB").resize((self.d, self.d), Image.Resampling.LANCZOS)
            else:
                x, y, side, _ = map(int, self.crops[src])
                with Image.open(self.pack / "frames_25fps" / f"{src+1:05d}.jpg") as image:
                    head = image.crop((x, y, x+side, y+side)).convert("RGB").resize(
                        (self.d, self.d), Image.Resampling.LANCZOS)
            draw.ellipse(tuple(self.u(v) for v in (64, 1325, 374, 1635)), fill=CREAM)
            pic.paste(head, (self.u(68), self.u(1329)), self.mask)
        j = bisect_right(self.starts, index) - 1
        if j >= 0 and index < round(self.plan["cues"][j]["end"] * FPS):
            text = self.plan["cues"][j]["text"]
            left, width = (410, 535) if self.beside[j] else (96, 888)
            tile = _label(text, self.u(width), self.u(252), self.u(64), not self.beside[j])
            pic.paste(tile, (self.u(left), self.u(1360)), tile)
            draw.rounded_rectangle(tuple(self.u(x) for x in (left, 1336, left+width, 1340)),
                                   radius=2, fill=(63, 86, 99))
            bar = max(4, round(width*(index+1)/len(self.plan["frames"])))
            draw.rounded_rectangle(tuple(self.u(x) for x in (left, 1336, left+bar, 1340)), radius=2, fill=GOLD)
        return pic


def render_real_pip_episode(folder, timeline, beats, lang, width, height, driving_voice, mixed_audio,
                            out_mp4, cover_png, *, sky_overlay=None, clip_start=0., duration=None,
                            closing_fade=True):
    plan, crops, pack, jobs, work = prepare(folder, timeline, beats, lang, driving_voice,
                                           clipped="voice_offset" in timeline)
    layout = Layout(width, height, timeline, plan, crops, pack, sky_overlay, clip_start)
    n = len(plan["frames"])
    duration = float(timeline["duration"])
    vf = "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p"
    if closing_fade and duration > 1 and plan.get("presence") != "always":
        vf += f",fade=t=out:st={duration-.24}:d=0.24"
    with tempfile.TemporaryDirectory(dir=work) as temp:
        scratch = Path(temp)
        repaired = run_repairs(pack, jobs, driving_voice, scratch) if jobs else {}
        if plan.get("lip_sync") == "musetalk" and repaired.keys() != set(range(n)):
            raise RuntimeError(f"Incomplete MuseTalk output. Expected all {n} frames, got {len(repaired)}.")
        encoded = scratch / "encoded.mp4"
        command = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                   "-s", f"{width}x{height}", "-framerate", str(FPS), "-i", "-", "-i", str(mixed_audio),
                   "-map", "0:v", "-map", "1:a", "-filter_threads", "2", "-vf", vf, "-c:v", "libx264",
                   "-threads", "4", "-preset", "fast", "-crf", "16", "-colorspace", "bt709",
                   "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "192k",
                   "-af", f"apad,atrim=duration={duration}", "-movflags", "+faststart", str(encoded)]
        first = next((s for s in plan["spans"] if s["mode"] != "content"), None)
        cover_at = (first["start_frame"] + first["end_frame"])//2 if first else min(FPS, n//2)
        if plan["visible_frames"] and plan["frames"][cover_at] < 0:
            cover_at = min((i for i, f in enumerate(plan["frames"]) if f >= 0), key=lambda i: abs(i - cover_at))
        with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
            for i, content in enumerate(layout.decode(0, n)):
                image = layout.compose(i, content, repaired)
                if i == cover_at:
                    image.save(scratch / "cover.png")
                proc.stdin.write(image.tobytes())
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Failed to encode real presenter film")
        encoded.replace(out_mp4)
        (scratch / "cover.png").replace(cover_png)
    report = dict(pack_name=plan["pack"], presence=plan.get("presence", "cutaways"),
                  lip_sync=plan.get("lip_sync", "off"),
                  fps=FPS, frames=n, visible_frames=plan["visible_frames"],
                  visible_percent=round(100 * plan["visible_frames"] / n, 2),
                  repaired_frames=len(repaired), segment=plan["segment"])
    (work / "render_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _build_qa_grid(frame_items: list[dict], grid_path: Path, title: str) -> None:
    if not frame_items:
        return
    cols = min(4, len(frame_items))
    rows = math.ceil(len(frame_items) / cols)
    tw, th = 270, 480
    pad, hdr_h, cap_h = 14, 48, 30
    sheet = Image.new("RGB", (pad * (cols + 1) + tw * cols, hdr_h + pad * (rows + 1) + (th + cap_h) * rows), (16, 20, 30))
    ds = ImageDraw.Draw(sheet)
    try:
        ft = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 20)
        fc = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 14)
    except OSError:
        ft = fc = ImageFont.load_default()
    ds.text((pad, 13), title, fill=(240, 246, 255), font=ft)
    for idx, item in enumerate(frame_items):
        r, c = divmod(idx, cols)
        ox = pad + c * (tw + pad)
        oy = hdr_h + pad + r * (th + cap_h + pad)
        with Image.open(item["path"]) as frame:
            im = frame.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(im, (ox, oy))
        ds.rectangle([ox, oy + th, ox + tw, oy + th + cap_h], fill=(24, 30, 44))
        ds.text((ox + 8, oy + th + 7), str(item.get("label", f"t={item.get('t')}s")), fill=(224, 232, 244), font=fc)
    grid_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(grid_path, quality=95)


def render_real_pip_qa_frames(folder, timeline, beats, lang, width, height, *, driving_voice, qa_samples,
                              sky_overlay=None, clip_start=0.):
    plan, crops, pack, jobs, _ = prepare(folder, timeline, beats, lang, driving_voice,
                                        clipped="voice_offset" in timeline)
    layout = Layout(width, height, timeline, plan, crops, pack, sky_overlay, clip_start)
    review = folder / "robot2/review"
    dest = review / f"qa_frames_{lang}"
    dest.mkdir(parents=True, exist_ok=True)
    grid = dest / "real_pip_grid.jpg"
    last = len(plan["frames"])-1
    samples = {min(last, max(0, round(ts*FPS))): label for label, _, ts in qa_samples}
    if not plan["visible_frames"]:
        samples[min(last, FPS)] = "content"
    if plan.get("presence") == "always":
        samples[0] = "opening"
        samples[last] = "last_frame"
    for mode in ("real", "content", "repair"):
        first = next((s for s in plan["spans"] if s["mode"] == mode), None)
        if first:
            samples[(first["start_frame"]+first["end_frame"])//2] = mode
    for cut in plan.get("cutaways", [])[:3]:
        samples[(cut["start_frame"] + cut["end_frame"]) // 2] = cut["reason"]
    frames = []
    errors, warnings = [], []
    if jobs:
        warnings.append(dict(code="REPAIR_PREVIEW", message="Layout QA uses original camera frames. Check MuseTalk lip sync on the encoded cut."))
    recovery = review / f"sky_recovery_{lang}.json"
    if recovery.is_file() and json.loads(recovery.read_text()).get("degraded"):
        errors.append(dict(code="QA_SKY_DEGRADED", message="Repair the main content before final render."))
    for i, label in sorted(samples.items()):
        # Extract from the same 25 fps clock. Seek a little earlier for a low-fps QA source.
        a = max(0, i-FPS)
        still = deque(layout.decode(a, i-a+1), maxlen=1).pop()
        pic = layout.compose(i, still, {})
        path = dest / f"real_{i:06d}.png"
        pic.save(path)
        frames.append(dict(label=label, path=str(path), t=i/FPS, source_frame=plan["frames"][i]))
    _build_qa_grid(frames, grid, f"real_pip / {lang} / {plan['pack']}")
    out = review / f"qa_preflight_{lang}.json"
    result = dict(actor="real_pip", pack_name=plan["pack"], grid=str(grid), frames=frames,
                  lip_sync=plan["lip_sync"], planned_musetalk_frames=plan["planned_musetalk_frames"],
                  errors=errors, warnings=warnings, ok=not errors and bool(frames), report_path=str(out))
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
