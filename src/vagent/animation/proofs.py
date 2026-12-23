"""Frame-locked Blender evidence and conservative image comparisons for one take."""

from __future__ import annotations

from html import escape
import json
from pathlib import Path
import shutil
import subprocess

from ..delivery import _inside
from ..qa.motion import digest
from .v2.cache import save

WORKER = Path(__file__).with_name("proof_blender.py")
LAYERS = ("wire", "clay", "final")
LIMITS = {
    "lens": (0.90, 1.12),
    "shift_x": (-0.045, 0.045),
    "shift_y": (-0.045, 0.045),
    "exposure": (-0.6, 0.6),
}


class LowSpace(RuntimeError):
    """Do not start another resource-intensive stage on a nearly full volume."""


def require_space(project, estimated=0):
    # Allow for PNG headers, logs and the system's temporary working space.
    required = 1024**3 + estimated
    if shutil.disk_usage(project).free < required:
        raise LowSpace(f"磁盘空间不足，启动此阶段至少需要 {required/1024**3:.2f} GiB 可用空间")


def normalize(patch):
    """Only numeric, bounded adjustments. No executable data comes from reviewers."""
    if not isinstance(patch, dict) or patch.keys() - LIMITS.keys():
        raise ValueError("未知的镜头调整，只接受曝光、焦距倍率及水平或垂直偏移")
    result = {}
    for key, value in patch.items():
        lower, upper = LIMITS[key]
        if type(value) not in (int, float) or not lower <= value <= upper:
            raise ValueError(f"{key} 调整超限，允许 {lower} 至 {upper}")
        value = round(value, 6)
        if value != (1 if key == "lens" else 0):
            result[key] = value
    return result


def combine(base, change):
    """Always compare new proposals against the best take, without accumulating drift."""
    result = normalize(base)
    for key, value in normalize(change).items():
        low, high = LIMITS[key]
        adjusted = result.get(key, 1) * value if key == "lens" else result.get(key, 0) + value
        result[key] = max(low, min(high, adjusted))
    return normalize(result)


def windows(board):
    starts = [round(s["start"] * board["fps"]) for s in board["shots"]]
    ends = starts[1:] + [round(board["duration"] * board["fps"])]
    return {s["id"]: (first, end) for s, first, end in zip(board["shots"], starts, ends, strict=True)}


def select(board, shot="", frames=None):
    spans = windows(board)
    if frames is not None:
        if (
            not isinstance(frames, list)
            or not 1 <= len(frames) <= 6
            or any(type(n) is not int or n < 0 for n in frames)
            or frames != sorted(set(frames))
        ):
            raise ValueError("请给出 1 至 6 个递增、不重复、从零开始的帧号")
        shot = shot or next((key for key, (a, b) in spans.items() if a <= frames[0] < b), "")
    if frames is None and not shot:
        # The last consequential action before payoff is usually the hardest to read.
        shot = next(s["id"] for s in reversed(board["shots"]) if s["beat"] in ("choice", "escalation"))
    if shot not in spans:
        raise ValueError("镜号或帧号超出本集范围")
    start, end = spans[shot]
    if frames is None:
        frames = sorted({start + (end - start) * i // 10 for i in (1, 5, 9)})
    if any(n < start or n >= end for n in frames):
        raise ValueError(f"同一次返修必须在 {shot} 的 {start} 至 {end-1} 帧内")
    return shot, frames


def _stats(pic):
    from PIL import ImageStat

    gray = pic.convert("L")
    hist = gray.histogram()
    stat = ImageStat.Stat(gray)
    count = gray.width * gray.height
    return dict(
        luma=round(stat.mean[0], 3),
        contrast=round(stat.stddev[0], 3),
        black=round(sum(hist[:4]) / count, 5),
        white=round(sum(hist[-4:]) / count, 5),
    )


def render(project, directory, job, shot, frames, width, patch, remaining):
    """Use the same baked scene as the series worker for this shot."""
    scene = project / "scene.blend"
    if _inside(project, "shot_scenes.json").is_file():
        from . import series, series_cache

        board = series.cinema_edit(project, series.read(project / "animation.json"))
        scenes = series_cache.shot_scenes(project, board, digest(scene))
        if shot in scenes:
            scene = project / scenes[shot]["name"]
    height = width * 9 // 16
    require_space(project, len(frames) * len(LAYERS) * width * height * 4)
    directory.mkdir()
    output = directory / "plates"
    output.mkdir()
    spec = dict(
        output=str(output),
        frames=frames,
        width=width,
        height=height,
        total_frames=job["frames"],
        profile=job["profile"],
        patch=normalize(patch),
    )
    path = directory / "job.json"
    save(path, spec)
    with (directory / "blender.log").open("wb") as log:
        args = [
            "blender",
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            str(scene),
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "-P",
            str(WORKER),
            "--",
            str(path),
        ]
        result = subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=remaining(),
            cwd=directory,
        )
    if result.returncode:
        raise RuntimeError(f"Blender 三层试拍失败，请检查 {directory/'blender.log'}")
    rows = []
    for frame in frames:
        paths = {layer: _inside(output, f"f{frame:06d}_{layer}.png") for layer in LAYERS}
        rows.append(dict(frame=frame, shot=shot, **paths))
    return rows


def describe(samples, width):
    from PIL import Image

    evidence = []
    for row in samples:
        hashes = {}
        for layer in LAYERS:
            path = row[layer]
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"缺少原始 {layer} 画面")
            with Image.open(path) as pic:
                if pic.format != "PNG" or pic.size != (width, width * 9 // 16):
                    raise ValueError("三层试拍图片的格式或尺寸与本轮不符")
                pic.load()
                if layer == "final":
                    stats = _stats(pic)
            hashes[layer] = digest(path)
        evidence.append(dict(frame=row["frame"], shot=row["shot"], hashes=hashes, stats=stats))
    return evidence


def compare(before, after):
    """Quantify regressions, never interpret contrast as artistic quality."""
    from PIL import Image, ImageChops, ImageStat

    differences = []
    for a, b in zip(before, after, strict=True):
        if (a["frame"], a["shot"]) != (b["frame"], b["shot"]):
            raise ValueError("需要严格相同的时点和镜头才能比较")
        with Image.open(a["final"]) as old, Image.open(b["final"]) as new:
            if old.size != new.size:
                raise ValueError("对比画面尺寸不同")
            diff = ImageChops.difference(old.convert("RGB"), new.convert("RGB"))
            x, y = _stats(old), _stats(new)
            reason = ""
            if y["contrast"] < max(1, x["contrast"] * 0.55):
                reason = "画面反差丢失"
            elif max(y[k] - x[k] for k in ("black", "white")) > 0.035:
                reason = "大面积新增死黑或过曝"
            differences.append(
                dict(frame=a["frame"], mean_delta=round(sum(ImageStat.Stat(diff).mean) / 3, 4), veto=reason)
            )
    return differences


def verify(folder, report):
    for i, version in enumerate(report["takes"]):
        if (
            not isinstance(version, dict)
            or version.get("name") != f"take-{i:02d}"
            or not isinstance(version.get("samples"), list)
            or not version["samples"]
        ):
            raise ValueError("试拍版本编号无效")
        root = _inside(folder, f"take-{i:02d}/plates")
        for sample in version["samples"]:
            if (
                not isinstance(sample, dict)
                or type(sample.get("frame")) is not int
                or not isinstance(sample.get("hashes"), dict)
            ):
                raise ValueError("试拍画面记录无效")
            for layer in LAYERS:
                path = _inside(root, f'f{sample["frame"]:06d}_{layer}.png')
                if not path.is_file() or digest(path) != sample["hashes"].get(layer):
                    raise ValueError("同帧证据已变更，停止采纳")


def recover(folder, previous, report, patch, target):
    """Copy only matching image sets from a prior run. Votes are always fresh."""
    keys = ("source", "shot", "frames", "width", "initial")
    if any(previous.get(k) != report[k] for k in keys):
        raise ValueError("上次试拍的场景、镜头、时刻、尺寸或初始调整与本次不符")
    for i, take in enumerate(previous["takes"]):
        if take.get("patch") != patch:
            continue
        source = _inside(folder, f"take-{i:02d}/plates")
        output = target / "plates"
        output.mkdir(parents=True)
        rows = []
        require_space(folder, len(report["frames"]) * 3 * report["width"] ** 2 * 4)
        for n in report["frames"]:
            row = dict(frame=n, shot=report["shot"])
            for layer in LAYERS:
                name = f"f{n:06d}_{layer}.png"
                row[layer] = output / name
                shutil.copyfile(_inside(source, name), row[layer])
            rows.append(row)
        if describe(rows, report["width"]) != take["samples"]:
            raise ValueError("恢复的试拍与原始证据不符")
        return rows
    return None


def gallery(folder, report):
    """Local, portable side-by-side sheet. Escape all story and model text."""
    roles = {
        "geometry": "几何",
        "performance": "表演",
        "camera": "摄影",
        "verifier": "换位盲审",
        "render": "试拍",
        "recover": "恢复",
    }
    verdicts = {
        "uncertain": "证据不足",
        "keep": "保留",
        "revise": "需返修",
        "tie": "无明显差异",
        "candidate": "选试改",
        "baseline": "选原版",
    }
    state = {"proof": "仅试拍", "needs_review": "待复核", "keep": "保留原版", "improved": "试改获选"}
    body = []
    for take in report["takes"]:
        name = take["name"]
        prev = take["against"]
        names = [prev, name] if prev else [name]
        labels = " · ".join(names)
        recovered = " · 复用已校验的画面" if take.get("recovered") else ""
        body.append(
            f'<section><h2>{labels}{recovered}</h2><p>{escape(take["decision"])} · '
            + escape(json.dumps(take["patch"], ensure_ascii=False))
            + "</p>"
        )
        for vote in take["reviews"]:
            title = roles[vote["role"]] + ("（交换后）" if vote.get("reverse") else "")
            observation = "" if vote.get("invalid") else vote["finding"]
            body.append(
                "<p>"
                + escape(
                    f'{title} · {verdicts[vote["verdict"]]} · f{vote["frame"]} '
                    f'· {observation} {vote["reason"]}'
                )
                + "</p>"
            )
        for sample in take["samples"]:
            frame = sample["frame"]
            diff = next((d for d in take.get("differences", []) if d["frame"] == frame), None)
            delta = f' · 平均像素差 {diff["mean_delta"]:.2f} / 255 {escape(diff["veto"])}' if diff else ""
            body.append(f'<h3>f{frame} · {frame/report["fps"]:.3f} s{delta}</h3>')
            for layer, label in zip(LAYERS, ("线框", "白模", "材质与灯光")):
                body.append("<div>")
                for key in names:
                    path = f"{key}/plates/f{frame:06d}_{layer}.png"
                    body.append(
                        f'<figure><a href="{path}"><img loading="lazy" src="{path}" alt="{label}"></a>'
                        f"<figcaption>{key} · {label}</figcaption></figure>"
                    )
                body.append("</div>")
        body.append("</section>")
    template = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'">
<title>VAgent 同帧审片</title><style>
body{margin:3vw auto;background:#11151c;color:#e9edf4;font:16px/1.6 system-ui;width:min(94%,1140px)}
section{border-top:1px solid #3a434f;margin:32px 0}div{display:flex;gap:1%}figure{margin:0 0 1em;width:49.5%}
img{width:100%;display:block}figcaption,p{color:#b4c3d6}h3{color:#88d9c3}h1{font-size:1.6rem}
</style>"""
    title = escape(report["title"] + " / " + report["shot"])
    info = escape(
        f'{state[report["status"]]} · {report["stop"]} · 最佳版本 {report["best"] or "未选出"}'
        f' · {report["elapsed"]} / {report["seconds"]} 秒'
    )
    costs = " · ".join(f'{roles[p["phase"]]} {p["seconds"]:.1f}s' for p in report["phases"])
    page = template + f'<h1>{title}</h1><p>{escape(report["goal"])}</p><p>{info}</p><p>{costs}</p>'
    page += "<p>像素差只反映画面的变化幅度。单镜抽样仍需结合整集动态画面复核。</p>"
    page += "".join(body) + "</html>"
    (folder / "index.html").write_text(page, encoding="utf-8")
