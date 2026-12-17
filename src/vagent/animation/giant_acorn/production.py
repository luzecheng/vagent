"""Production orchestrator for 《第 1 集：巨无霸橡果》 (VAgent Animation Studio).

Handles:
  - 3-worker parallel Blender EEVEE rendering (2250 frames @ 15fps animated cadence -> 30fps 1080x1920 export)
  - Editable GiantAcorn.blend save
  - 48 kHz stereo silent-comedy soundtrack synthesis
  - Visible title cover frame + embedded MP4 artwork + classic iris-out fade
  - 16-frame contact sheet (`shots.jpg`)
  - VAgent Animation Studio gallery metadata (`animation.json`, `build/board.json`, `rendered.json`, `timeline.json`, `review.json`, `studio.html`)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import sound

HERE = Path(__file__).resolve().parent
DURATION_S = 150.0
RENDER_FPS = 15
EXPORT_FPS = 30
TOTAL_RENDER_FRAMES = int(round(DURATION_S * RENDER_FPS))  # 2250

SHOTS = (
    (1, 0, 5, "阳光草坪全景推向蓬松大尾巴", "轻快弦乐拨奏、微风鸟鸣"),
    (2, 5, 10, "阿栗得意梳理大尾巴，晃动小黄帽", "单簧管旋律、刷毛沙沙声"),
    (3, 10, 13, "金光斜射阿栗脸庞，眯眼仰望树梢", "竖琴滑音、星芒叮声"),
    (4, 13, 18, "树梢顶端巨无霸橡果闪耀金色光芒", "神圣合唱与竖琴琶音"),
    (5, 18, 22, "阿栗两眼放光流口水，推帽自信拍胸脯", "吸口水声、砰砰拍胸、进行曲起拍"),
    (6, 22, 26, "阿栗原地刨土助跑，疾驰冲向大橡树", "空转加速音、破风咻声"),
    (7, 26, 30, "阿栗沿着树干高速上窜逼近窄树杈", "木琴上行、密集抓挠树皮"),
    (8, 30, 36, "圆滚滚肚子死死卡在V字树杈疯狂挣扎", "Duang卡住、橡胶挤压、憋气闷哼"),
    (9, 36, 40, "蓄力拔出，香槟木塞般弹射抛物线飞出", "清脆啵声、下坠滑音哨"),
    (10, 40, 44, "一头扎进路边铁皮垃圾桶，大尾巴垂头晃动", "哐当撞桶、低音大号泄气声"),
    (11, 44, 49, "阿栗顶着香蕉皮爬出，甩掉后眼神燃起斗志", "鬼祟巴松管、灵光一闪叮声"),
    (12, 49, 55, "阿栗撬起公园长椅搭跷跷板，搬大石头就位", "马戏团忙乱节奏、搬石闷响"),
    (13, 55, 60, "阿栗叉腰站上长椅低端等待起飞，大石轰然坠落", "定音鼓急促滚奏、巨石破风"),
    (14, 60, 64, "大石砸偏边缘，长椅横甩掀飞金属垃圾桶盖", "轰咔撞木、铁盖高速旋飞"),
    (15, 64, 68, "垃圾桶盖旋转飞来精准扣在阿栗头上嗡鸣冒星", "大钟巨响铛——、蚊香眼星芒"),
    (16, 68, 73, "阿栗绑上彩色弹力绳蓄力，泰山般荡向高空", "冒险号角、橡皮筋拉紧、咻声"),
    (17, 73, 79, "升格慢动作悬停树梢，虔诚伸爪逼近巨无霸橡果", "抒情华尔兹、心跳扑通"),
    (18, 79, 84, "高冷鸽面无表情滑入树枝，死鱼眼冷漠凝视", "唱片刮停死寂、拍翅声、冷淡咕声"),
    (19, 84, 88, "高冷鸽慢条斯理抬红爪轻描淡写勾断果蒂", "留白静音、果蒂脆断咔嗒"),
    (20, 88, 92, "巨无霸橡果砸扁阿栗脑袋，悬空半拍抱果坠落", "沉闷咚声、重力延迟、尖啸下坠"),
    (21, 92, 97, "阿栗抱果砸落草坪，橡果弹起如保龄球滚远", "狂乱追逐交响爆发、咣声、隆隆滚远"),
    (22, 97, 102, "阿栗翻身爬起在斜坡后发足狂追飞扑", "弦乐全速狂飙、密集脚步啪嗒"),
    (23, 102, 108, "阿栗踩上滚果变成失控平衡车，风车手臂狂飙", "木琴急促扫音、高频踩踏与呼啸风声"),
    (24, 108, 115, "擦撞喷泉雕塑倒栽水池，十米水柱喷涌冲天", "石像轰隆崩塌、高压水柱喷射"),
    (25, 115, 122, "撞歪自动贩卖机汽水罐如中大奖漫天喷射", "哐啷巨响、易拉罐雨叮当、砸帽咚声"),
    (26, 122, 130, "借护栏斜坡腾空剪影，连鼠带果扎湖炸巨型水花", "腾空骤停泛音、巨型扑通水花、大镲收尾"),
    (27, 130, 134, "湖面浪花平息，水面冒出咕噜噜大气泡", "空灵钢琴单音、水下气泡声"),
    (28, 134, 139, "落汤鼠阿栗冒头叹气，水下巨无霸橡果沉入湖底", "委屈巴松管、水下沉闷落底"),
    (29, 139, 144, "头顶小黄帽扑腾抖动，兜住一条活蹦乱跳小鱼", "竖琴清脆拨弦、鱼尾拍水啪嗒"),
    (30, 144, 150, "阿栗愣住错拍眨眼，绽放缺心眼傻笑顶鱼大摇大摆走开", "错拍眨眼叮叮、主题乐欢快回归"),
)


def _run_blender(project: Path, mode: str, *extra: str, samples: int = 12, res_x: int = 720, res_y: int = 1280):
    cmd = [
        "blender", "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "3",
        "-P", str(HERE / "episode.py"), "--", str(project), mode, *extra,
    ]
    env = {**os.environ, "ACORN_W": str(res_x), "ACORN_H": str(res_y), "ACORN_SAMPLES": str(samples)}
    subprocess.run(cmd, env=env, check=True)


def _load_cn_font(size: int):
    for p in (
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
    ):
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def build_cover(project: Path) -> Path:
    """Create crisp 1080x1920 cover artwork from Ali's starry-eyed discovery shot (t=20s -> f0300)."""
    frames = project / "build" / "frames"
    src = frames / "f0300.jpg"
    if not src.is_file():
        src = frames / "f0000.jpg"
    im = Image.open(src).convert("RGB").resize((1080, 1920), Image.Resampling.LANCZOS)
    overlay = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    dr = ImageDraw.Draw(overlay)
    # Soft warm bottom gradient scrim for legible cover title
    for y in range(1320, 1920):
        a = int(190 * ((y - 1320) / 600.0) ** 1.35)
        dr.line([(0, y), (1080, y)], fill=(14, 34, 30, a))
    # Subtle top badge scrim
    dr.rounded_rectangle([320, 96, 760, 156], radius=28, fill=(18, 42, 38, 175))
    f_badge = _load_cn_font(30)
    f_title = _load_cn_font(96)
    f_sub = _load_cn_font(40)
    dr.text((540, 126), "无对白 3D 默片喜剧 · 第 1 集", font=f_badge, fill=(255, 224, 118, 255), anchor="mm")
    dr.text((540, 1590), "巨无霸橡果", font=f_title, fill=(255, 246, 214, 255), anchor="mm", stroke_width=4, stroke_fill=(24, 52, 42, 230))
    dr.text((540, 1705), "阿栗 × 高冷鸽 · 2分30秒完整版", font=f_sub, fill=(255, 214, 98, 255), anchor="mm")
    out = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
    cover_path = project / "build" / "cover.jpg"
    out.save(cover_path, quality=94, subsampling=0)
    return cover_path


def build_contact_sheet(project: Path) -> Path:
    frames = project / "build" / "frames"
    # 16 iconic beats across all 4 acts
    times = [2.5, 7.5, 15.5, 20.0, 28.0, 33.0, 42.0, 58.0, 66.0, 76.5, 86.3, 105.0, 112.0, 119.0, 128.0, 146.5]
    w, h = 360, 640
    sheet = Image.new("RGB", (4 * w + 5 * 10, 4 * h + 5 * 10), "#102826")
    draw = ImageDraw.Draw(sheet)
    font = _load_cn_font(22)
    for i, ts in enumerate(times):
        fidx = min(TOTAL_RENDER_FRAMES - 1, max(0, int(round(ts * RENDER_FPS))))
        fp = frames / f"f{fidx:04d}.jpg"
        im = Image.open(fp).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
        x = 10 + (i % 4) * (w + 10)
        y = 10 + (i // 4) * (h + 10)
        sheet.paste(im, (x, y))
        draw.rounded_rectangle([x + 10, y + 10, x + 135, y + 44], radius=8, fill=(14, 34, 30))
        draw.text((x + 22, y + 15), f"{int(ts // 60):02d}:{int(ts % 60):02d}", font=font, fill=(255, 218, 105))
    out = project / "shots.jpg"
    sheet.save(out, quality=93, subsampling=0)
    return out


def encode_mp4(project: Path, cover_path: Path) -> tuple[Path, dict]:
    frames = project / "build" / "frames"
    mix_wav = project / "build" / "mix.wav"
    out_mp4 = project / "animation_zh.mp4"
    tmp_mp4 = project / "build" / "candidate.mp4"

    # Encode 15fps animated cadence -> crisp 1080x1920 30fps H.264 + 48kHz stereo AAC + embedded cover art!
    # Also show crisp cover artwork cleanly from frame 0 (0.0 -> 1.3s smooth dissolve into opening park lawn)
    # while preserving exact 150.0s frame sync with every Foley cue, plus smooth fade-out at 149.2 -> 150.0s!
    fc = (
        "[0:v]scale=1080:1920:flags=lanczos,fps=30,format=rgba[base];"
        "[2:v]scale=1080:1920:flags=lanczos,loop=-1:1:0,trim=duration=1.6,fps=30,format=rgba,"
        "fade=t=out:st=0.85:d=0.65:alpha=1[cov];"
        "[base][cov]overlay=0:0:eof_action=pass,"
        "fade=t=out:st=149.2:d=0.8:color=black,"
        "scale=in_range=full:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,"
        "format=yuv420p[vout]"
    )
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-xerror",
        "-framerate", str(RENDER_FPS), "-start_number", "0", "-i", str(frames / "f%04d.jpg"),
        "-i", str(mix_wav),
        "-i", str(cover_path),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "1:a:0", "-map", "2:v:0",
        "-c:v:0", "libx264", "-preset", "medium", "-crf", "16", "-g", "30",
        "-color_primaries:v:0", "bt709", "-color_trc:v:0", "bt709", "-colorspace:v:0", "bt709",
        "-c:a", "aac", "-ar", "48000", "-b:a", "224k", "-metadata:s:a:0", "language=zxx",
        "-c:v:1", "copy", "-disposition:v:1", "attached_pic",
        "-metadata", "title=第 1 集：巨无霸橡果",
        "-t", str(DURATION_S), "-movflags", "+faststart",
        str(tmp_mp4),
    ]
    subprocess.run(cmd, check=True)

    # Probe & verify encoded MP4
    probe = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(tmp_mp4)]
        ).decode("utf-8")
    )
    vstream = next(s for s in probe["streams"] if s["codec_type"] == "video" and s.get("disposition", {}).get("attached_pic") != 1)
    astream = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    tmp_mp4.replace(out_mp4)
    report = {
        "file": out_mp4.name,
        "width": int(vstream["width"]),
        "height": int(vstream["height"]),
        "export_fps": 30,
        "internal_render_resolution": "720x1280",
        "internal_animation_cadence_fps": RENDER_FPS,
        "duration_s": round(float(probe["format"]["duration"]), 2),
        "audio_codec": astream["codec_name"],
        "audio_rate": int(astream["sample_rate"]),
        "audio_channels": int(astream["channels"]),
        "dialogue": False,
        "engine": "BLENDER_EEVEE (Apple Silicon Metal)",
        "sha256": hashlib.sha256(out_mp4.read_bytes()).hexdigest(),
    }
    return out_mp4, report


def write_studio_files(project: Path, report: dict):
    """Write gallery-compatible metadata (`vagent.curly/1` silent format) + interactive review page `studio.html`."""
    shots_payload = [
        {"id": i, "start": a, "end": b, "visual": v, "sound": s, "notes": ""}
        for i, a, b, v, s in SHOTS
    ]
    board = {
        "format": "vagent.curly/1",
        "title": "第 1 集：巨无霸橡果｜2分30秒完整版",
        "lang": "zh",
        "dialogue": False,
        "timeline": "timeline.json",
        "episode_start": 0,
        "episode_end": 150,
        "fps": 30,
        "shots": shots_payload,
    }
    board_json = json.dumps(board, ensure_ascii=False, indent=2) + "\n"
    (project / "animation.json").write_text(board_json, encoding="utf-8")
    (project / "build" / "board.json").write_text(board_json, encoding="utf-8")
    (project / "rendered.json").write_text(board_json, encoding="utf-8")

    timeline = {
        "format": "vagent.giant_acorn.timeline/1",
        "title": "第 1 集：巨无霸橡果",
        "fps": 30,
        "duration": 150,
        "shots": shots_payload,
    }
    (project / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project / "review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write clean interactive silent-film review studio page
    data_str = json.dumps({"title": "第 1 集：巨无霸橡果", "shots": shots_payload, "report": report}, ensure_ascii=False).replace("<", "\\u003c")
    html = STUDIO_HTML.replace("__DATA__", data_str)
    (project / "studio.html").write_text(html, encoding="utf-8")


STUDIO_HTML = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>第 1 集：巨无霸橡果 · VAgent Animation Studio</title>
<style>
:root{--ink:#143832;--gold:#ffc94d;--bg:#f6f1e4;--card:#fffdf8;--muted:#5c6e68;--line:#dcd6c7}
*{box-sizing:border-box}body{margin:auto;max-width:1240px;padding:22px 4vw 48px;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,"PingFang SC",sans-serif}
header{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;padding-bottom:16px;border-bottom:1px solid var(--line);margin-bottom:22px}
h1{margin:0;font:700 clamp(24px,3vw,36px)/1.3 "Songti SC",serif}
nav{display:flex;gap:10px;flex-wrap:wrap}
a,button{font:inherit;padding:8px 14px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--ink);text-decoration:none;cursor:pointer;font-weight:600}
a.primary{background:var(--ink);color:#fff;border-color:var(--ink)}
main{display:grid;grid-template-columns:minmax(290px,.82fr) minmax(360px,1.18fr);gap:24px;align-items:start}
aside{position:sticky;top:14px;background:var(--ink);color:#fff;padding:16px;border-radius:18px}
video{width:100%;aspect-ratio:9/16;border-radius:10px;background:#0a1c19;display:block}
.meta{font-size:13px;color:#b8d1ca;margin-top:10px}
.shots{display:grid;gap:8px}
.shot{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;cursor:pointer;transition:.15s}
.shot:hover,.shot.active{border-color:#d8921a;background:#fff8e6}
.shot b{color:#a84918;margin-right:8px}
.shot small{display:block;color:var(--muted);margin-top:4px}
@media(max-width:800px){main{grid-template-columns:1fr}}
</style>
<header>
  <div><h1>第 1 集：巨无霸橡果</h1><small style="color:var(--muted)">VAgent Animation Studio · 无对白 3D 默片喜剧（02:30 / 30 镜）</small></div>
  <nav><a href="shots.jpg" target="_blank">16 帧总览</a><a href="GiantAcorn.blend" download>下载 .blend 工程</a><a class="primary" href="animation_zh.mp4" download>下载成片 MP4</a></nav>
</header>
<main>
  <aside>
    <video id="vid" controls playsinline poster="build/cover.jpg" src="animation_zh.mp4"></video>
    <div class="meta" id="meta"></div>
  </aside>
  <section class="shots" id="shots"></section>
</main>
<script type="application/json" id="payload">__DATA__</script>
<script>
const {shots, report} = JSON.parse(document.getElementById('payload').textContent);
const vid = document.getElementById('vid'), box = document.getElementById('shots');
document.getElementById('meta').textContent = `${report.width}×${report.height} · ${report.export_fps}fps · ${report.duration_s}s · ${report.audio_rate}Hz 立体声无对白`;
shots.forEach(s => {
  const el = document.createElement('div');
  el.className = 'shot';
  el.innerHTML = `<b>S${String(s.id).padStart(2,'0')}</b><span>${String(Math.floor(s.start/60)).padStart(2,'0')}:${String(s.start%60).padStart(2,'0')}–${String(Math.floor(s.end/60)).padStart(2,'0')}:${String(s.end%60).padStart(2,'0')}</span> · ${s.visual}<small>音效：${s.sound}</small>`;
  el.onclick = () => { vid.currentTime = s.start; vid.play(); };
  box.appendChild(el);
});
vid.ontimeupdate = () => {
  const t = vid.currentTime;
  Array.from(box.children).forEach((el, i) => el.classList.toggle('active', t >= shots[i].start && t < shots[i].end));
};
</script></html>"""


def produce(project: Path, workers: int = 3, samples: int = 10, res_x: int = 720, res_y: int = 1280) -> Path:
    project = project.resolve()
    project.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # 1. Sound synthesis
    sound.render(project)

    # 2. Save editable .blend
    _run_blender(project, "save", samples=samples, res_x=res_x, res_y=res_y)

    # 3. Render 2250 frames across parallel Metal Blender workers
    chunk = (TOTAL_RENDER_FRAMES + workers - 1) // workers
    ranges = [(i * chunk, min(TOTAL_RENDER_FRAMES, (i + 1) * chunk)) for i in range(workers) if i * chunk < TOTAL_RENDER_FRAMES]
    print(f"Rendering {TOTAL_RENDER_FRAMES} frames across {len(ranges)} parallel Blender workers: {ranges}", flush=True)
    with ThreadPoolExecutor(max_workers=len(ranges)) as pool:
        futs = [pool.submit(_run_blender, project, "render", str(a), str(b), samples=samples, res_x=res_x, res_y=res_y) for a, b in ranges]
        for f in futs:
            f.result()

    # 4. Cover artwork, contact sheet, MP4 encode & VAgent studio metadata
    cover = build_cover(project)
    build_contact_sheet(project)
    mp4, report = encode_mp4(project, cover)
    write_studio_files(project, report)
    print(f"DONE in {time.time() - t0:.1f}s -> {mp4}", flush=True)
    return mp4


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", type=Path)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--samples", type=int, default=10)
    ap.add_argument("--res-x", type=int, default=720)
    ap.add_argument("--res-y", type=int, default=1280)
    args = ap.parse_args()
    produce(args.project, workers=args.workers, samples=args.samples, res_x=args.res_x, res_y=args.res_y)
