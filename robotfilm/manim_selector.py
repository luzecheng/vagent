"""Select and cache Manim diagrams for Robot episodes.

Manim is deliberately an overlay renderer: it produces transparent PNG frames,
while robotfilm remains responsible for the world, robot, subtitles and final
video composition. A failed Manim render returns no mapping so the native
robot animation remains the fallback.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def _manim_bin() -> str | None:
    configured = os.environ.get("MANIM_BIN")
    candidates = [configured] if configured else []
    candidates.extend([
        "/Users/luzhongliang/manim_project/.venv/bin/manim",
        shutil.which("manim"),
    ])
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def _diagram_for(shot: dict, lang: str) -> dict:
    return dict(shot.get(f"diagram_{lang}") or shot.get("diagram") or {})


def _choose(diagram: dict, narration: str) -> tuple[bool, str]:
    engine = str(diagram.get("engine", "auto")).lower()
    if engine == "manim":
        return True, "explicit engine=manim"
    if engine in {"none", "off"}:
        return False, f"explicit engine={engine}"
    if engine == "svg":
        return True, "legacy SVG request upgraded to Manim"
    kind = str(diagram.get("kind", "")).lower()
    labels = " ".join(str(x) for x in diagram.get("labels", []))
    text = f"{kind} {labels} {narration}".lower()
    technical_terms = ("公式", "曲线", "坐标", "算法", "数据", "输入", "输出", "模型", "产品",
                       "技术", "流程", "步骤", "状态", "formula", "curve", "algorithm", "data",
                       "input", "output", "model", "product", "process", "state")
    if kind in {"curve", "formula", "algorithm", "state_machine"}:
        return True, f"technical diagram kind={kind}"
    if kind in {"flow", "cycle", "comparison_split", "question_triad"} and any(term in text for term in technical_terms):
        return True, "technical terms in diagram plan"
    # Every remaining explanatory shot gets the generic animated Manim flow;
    # there is no SVG fallback anymore.
    return True, "generic explanatory animation"


def _template_for(diagram: dict, narration: str) -> str:
    """Choose a semantic Manim template, keeping storyboard intent explicit."""
    explicit = str(diagram.get("template", "")).strip().lower()
    if explicit:
        return explicit
    text = " ".join([str(diagram.get("kind", "")),
                     " ".join(str(x) for x in diagram.get("labels", [])),
                     narration]).lower()
    if any(word in text for word in ("475%", "算力", "throughput", "cpu", "compute", "性能", "利用率")):
        return "metric_burst"
    if any(word in text for word in ("pytest", "测试", "绿灯", "passed", "unit test", "全部通过", "136")):
        return "tests_green"
    if any(word in text for word in ("零拷贝", "memoryview", "zero-copy", "memory", "内存", "27gb")):
        return "zero_copy"
    if any(word in text for word in ("代码补全", "系统合伙人", "architecture", "架构", "模块", "pipeline", "流程")):
        return "architecture_flow"
    if "comparison" in text or "对比" in text:
        return "comparison_split"
    return "flow"


def _scene_source(labels: list[str], title: str, kind: str, template: str = "flow") -> str:
    labels_json = json.dumps([str(x)[:18] for x in labels[:4]], ensure_ascii=False)
    title_json = json.dumps(str(title)[:32], ensure_ascii=False)
    kind_json = json.dumps(kind)
    template_json = json.dumps(template)
    return f'''from manim import *
import numpy as np


class GeneratedDiagram(Scene):
    def construct(self):
        labels = {labels_json}
        title = {title_json}
        kind = {kind_json}
        template = {template_json}
        if title:
            title_mob = Text(title, font_size=28, weight=BOLD).to_edge(UP, buff=0.35)
            self.play(Write(title_mob), run_time=0.45)
        count = max(1, len(labels))
        colours = [BLUE_C, YELLOW_C, GREEN_C, RED_C]

        if template == "tests_green":
            terminal = RoundedRectangle(corner_radius=0.18, width=10.2, height=5.2,
                                        stroke_color="#2ea043", stroke_width=3, fill_color="#0d1117", fill_opacity=0.95)
            dots = VGroup(
                Dot(radius=0.10, color="#ff5f56"),
                Dot(radius=0.10, color="#ffbd2e"),
                Dot(radius=0.10, color="#27c93f")
            ).arrange(RIGHT, buff=0.18).move_to(terminal.get_corner(UL) + RIGHT * 0.55 + DOWN * 0.35)
            title_bar = Text("bash — pytest 8.3.4", font_size=18, color=GREY_B).move_to(terminal.get_top() + DOWN * 0.35)
            divider = Line(terminal.get_corner(UL) + DOWN * 0.7, terminal.get_corner(UR) + DOWN * 0.7, stroke_color="#30363d", stroke_width=1.5)
            prompt = Text("$ pytest tests/ -v", font_size=22, color=WHITE).next_to(divider, DOWN, aligned_edge=LEFT, buff=0.35).shift(RIGHT * 0.4)
            rows = [
                ("tests/test_antigravity_review.py .....", "PASSED", "#2ea043"),
                ("tests/test_episode_check.py ............", "PASSED", "#2ea043"),
                ("tests/test_visual_director.py .........", "PASSED", "#2ea043"),
            ]
            line_mobs = []
            last = prompt
            for file_part, pass_part, col in rows:
                f_mob = Text(file_part, font_size=19, color=GREY_A).next_to(last, DOWN, aligned_edge=LEFT, buff=0.22)
                p_mob = Text(pass_part, font_size=19, color=col, weight=BOLD).next_to(f_mob, RIGHT, buff=0.25)
                line_mobs.append(VGroup(f_mob, p_mob))
                last = f_mob

            summary_box = RoundedRectangle(corner_radius=0.10, width=9.2, height=0.7, stroke_color="#2ea043", stroke_width=2, fill_color="#1f6feb", fill_opacity=0.15)
            summary_text = Text("136 passed in 5.81s (100% test coverage)", font_size=20, color="#3fb950", weight=BOLD).move_to(summary_box)
            summary_group = VGroup(summary_box, summary_text).next_to(last, DOWN, buff=0.32).align_to(terminal, LEFT).shift(RIGHT * 0.5)

            self.play(Create(terminal), Create(dots), Write(title_bar), Create(divider), run_time=0.55)
            self.play(Write(prompt), run_time=0.3)
            for item in line_mobs:
                self.play(Write(item), run_time=0.28)
            self.play(Create(summary_box), Write(summary_text), Indicate(summary_group, color=GREEN_C), run_time=0.6)
        elif template == "metric_burst":
            axes = Axes(x_range=[0, 6, 1], y_range=[0, 6, 1], x_length=7.6, y_length=3.9,
                        axis_config={{"color": GREY_B, "stroke_width": 2}})
            baseline = axes.plot(lambda x: 1.2 + 0.1 * x, x_range=[0, 6], color=BLUE_C)
            burst = axes.plot(lambda x: 1.2 + 4.2 * (x / 6) ** 3, x_range=[0, 6], color=YELLOW_C)
            badge = Text("475% CPU · 8 Cores · 3x Speedup", font_size=26, color=YELLOW_C).next_to(axes, DOWN, buff=0.35)
            self.play(Create(axes), Create(baseline), run_time=0.55)
            self.play(Create(burst), run_time=0.9)
            self.play(Write(badge), Indicate(burst, color=YELLOW_C), run_time=0.7)
        elif template == "zero_copy":
            left = RoundedRectangle(corner_radius=0.15, width=3.2, height=1.1, stroke_color=RED_C, stroke_width=3, fill_color=BLACK, fill_opacity=0.8).shift(LEFT * 3.3)
            right = RoundedRectangle(corner_radius=0.15, width=3.2, height=1.1, stroke_color=GREEN_C, stroke_width=3, fill_color=BLACK, fill_opacity=0.8).shift(RIGHT * 3.3)
            source = Text("Heap: 27GB Churn", font_size=22, color=RED_C).move_to(left)
            sink = Text("Zero-Copy Stream", font_size=22, color=GREEN_C).move_to(right)
            arrow = Arrow(left.get_right(), right.get_left(), buff=0.2, color=YELLOW_C, stroke_width=6)
            zero = Text("memoryview + -tune animation", font_size=26, color=YELLOW_C).next_to(VGroup(left, right, arrow), DOWN, buff=0.55)
            self.play(Create(left), Write(source), Create(right), Write(sink), run_time=0.7)
            self.play(GrowArrow(arrow), run_time=0.6)
            self.play(Write(zero), Indicate(arrow, color=YELLOW_C), run_time=0.7)
        elif template == "architecture_flow":
            blocks = []
            for i, label in enumerate(labels[:4] or ["code", "agent", "system", "result"]):
                box = RoundedRectangle(corner_radius=0.14, width=2.1, height=0.9,
                                       stroke_color=colours[i % len(colours)], stroke_width=4, fill_opacity=0.16)
                box.move_to(RIGHT * ((i - 1.5) * 2.35))
                blocks.append((box, Text(label, font_size=22).move_to(box)))
            for i, (box, text_mob) in enumerate(blocks):
                self.play(Create(box), Write(text_mob), run_time=0.45)
                if i + 1 < len(blocks):
                    arrow = Arrow(box.get_right(), blocks[i + 1][0].get_left(), buff=0.12, color=WHITE, stroke_width=3)
                    self.play(GrowArrow(arrow), run_time=0.3)
            dot = Dot(blocks[0][0].get_center(), radius=0.10, color=YELLOW)
            self.add(dot)
            for box, _ in blocks[1:]:
                self.play(dot.animate.move_to(box.get_center()), run_time=0.45)
                self.play(Indicate(box, color=YELLOW_C), run_time=0.25)
        elif kind in {{"cycle", "loop"}}:
            radius = 2.0
            points = [np.array([radius * np.cos(i * TAU / count), radius * np.sin(i * TAU / count), 0])
                      for i in range(count)]
            boxes, texts = [], []
            for i, label in enumerate(labels):
                box = RoundedRectangle(corner_radius=0.12, width=2.0, height=0.78,
                                       stroke_color=colours[i % len(colours)], stroke_width=4, fill_opacity=0.15)
                box.move_to(points[i])
                boxes.append(box)
                texts.append(Text(label, font_size=20).move_to(box))
            self.play(*[Create(b) for b in boxes], *[Write(t) for t in texts], run_time=0.9)
            for i in range(count):
                path = CurvedArrow(points[i] + (points[i] / radius) * 0.58,
                                   points[(i + 1) % count] + (points[(i + 1) % count] / radius) * 0.58,
                                   angle=-0.45, color=WHITE, stroke_width=3)
                self.play(GrowArrow(path), run_time=0.28)
            dot = Dot(points[0], radius=0.10, color=YELLOW)
            self.add(dot)
            for i in range(count * 2):
                self.play(dot.animate.move_to(points[(i + 1) % count]), run_time=0.32)
            self.play(*[Indicate(b, color=YELLOW) for b in boxes], run_time=0.6)
        elif kind in {{"comparison_split", "comparison"}}:
            left = RoundedRectangle(corner_radius=0.12, width=2.5, height=1.05,
                                    stroke_color=BLUE_C, stroke_width=4, fill_opacity=0.15).shift(LEFT * 3.4)
            right = RoundedRectangle(corner_radius=0.12, width=2.5, height=1.05,
                                     stroke_color=GREEN_C, stroke_width=4, fill_opacity=0.15).shift(RIGHT * 3.4)
            ltext = Text(labels[0] if labels else "Before", font_size=22).move_to(left)
            rtext = Text(labels[-1] if labels else "After", font_size=22).move_to(right)
            arrow = Arrow(left.get_right(), right.get_left(), buff=0.22, color=YELLOW_C, stroke_width=4)
            marker = Text("→", font_size=34, color=YELLOW_C).move_to(ORIGIN)
            self.play(Create(left), Write(ltext), run_time=0.65)
            self.play(Write(marker), GrowArrow(arrow), run_time=0.55)
            self.play(Create(right), Write(rtext), run_time=0.65)
            self.play(Indicate(left, color=BLUE_C), Indicate(right, color=GREEN_C), run_time=0.8)
            if len(labels) > 2:
                middle = Text(labels[1], font_size=19, color=YELLOW_C).next_to(marker, DOWN, buff=0.18)
                self.play(FadeIn(middle), run_time=0.35)
        else:
            xs = [((i - (count - 1) / 2) * 3.0) for i in range(count)]
            boxes, texts = [], []
            for i, label in enumerate(labels):
                box = RoundedRectangle(corner_radius=0.12, width=2.35, height=1.05,
                                       stroke_color=colours[i % len(colours)], stroke_width=4, fill_opacity=0.15)
                box.move_to(RIGHT * xs[i])
                boxes.append(box)
                texts.append(Text(label, font_size=22).move_to(box))
            for i, box in enumerate(boxes):
                self.play(Create(box), Write(texts[i]), run_time=0.45)
                if i + 1 < len(boxes):
                    arrow = Arrow(box.get_right(), boxes[i + 1].get_left(), buff=0.16, color=WHITE, stroke_width=3)
                    self.play(GrowArrow(arrow), run_time=0.3)
            dot = Dot(boxes[0].get_center(), radius=0.10, color=YELLOW)
            self.add(dot)
            for box in boxes[1:]:
                self.play(dot.animate.move_to(box.get_center()), run_time=0.45)
                self.play(Indicate(box, color=YELLOW), run_time=0.25)
        self.wait(0.8)
'''


def select_and_render(folder: Path, timeline: dict, storyboard: dict | None, lang: str,
                      enabled: bool = True, fps: int = 30) -> dict[int, str]:
    if not enabled or not storyboard:
        return {}
    manim = _manim_bin()
    if not manim:
        return {}
    cache_root = folder / "robot2" / "manim" / lang
    cache_root.mkdir(parents=True, exist_ok=True)
    selected = {}
    report = {"lang": lang, "manim": manim, "shots": []}
    shots = {int(s.get("id", i + 1)): s for i, s in enumerate(storyboard.get("shots", []))}
    for shot_id, shot in shots.items():
        diagram = _diagram_for(shot, lang)
        use, reason = _choose(diagram, str(shot.get("narration", "")))
        row = {"shot_id": shot_id, "engine": "manim" if use else "native", "reason": reason}
        if not use:
            report["shots"].append(row)
            continue
        labels = [str(x) for x in diagram.get("labels", [])][:4] or ["Input", "Context", "Output"]
        fingerprint = hashlib.sha256(json.dumps({"template": 4, "diagram": diagram, "labels": labels, "lang": lang},
                                                  ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
        frame_dir = cache_root / f"shot_{shot_id:03d}_{fingerprint}"
        existing = sorted(frame_dir.glob("frame_*.png"))
        if existing:
            selected[shot_id] = str(frame_dir)
            row["frames"] = len(existing)
            report["shots"].append(row)
            continue
        frame_dir.mkdir(parents=True, exist_ok=True)
        scene_path = frame_dir / "generated_diagram.py"
        template = _template_for(diagram, str(shot.get("narration", "")))
        scene_path.write_text(_scene_source(labels, diagram.get("title", ""),
                                            str(diagram.get("kind", "flow")), template), encoding="utf-8")
        row["template"] = template
        media_dir = frame_dir / "_media"
        command = [manim, "render", "-q", "m", "--fps", str(fps), "--transparent",
                   "--format=png-sequence", "--media_dir", str(media_dir), str(scene_path), "GeneratedDiagram"]
        try:
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=180)
            rendered = sorted(media_dir.rglob("*.png"))
            for index, source in enumerate(rendered):
                shutil.copy2(source, frame_dir / f"frame_{index:04d}.png")
            if rendered:
                selected[shot_id] = str(frame_dir)
                row["frames"] = len(rendered)
            else:
                row["engine"] = "native"
                row["error"] = "Manim produced no frames"
        except (OSError, subprocess.SubprocessError) as exc:
            row["engine"] = "native"
            row["error"] = str(exc)[:300]
        report["shots"].append(row)
    (cache_root / "selection.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return selected


def _auto_sky_scene_source(shots_data: list[dict], lang: str, duration: float) -> str:
    payload_json = json.dumps(shots_data, ensure_ascii=False)
    is_en = lang == "en"
    return f'''"""Auto-generated below-the-moon continuous Manim sky overlay ({lang})."""
from __future__ import annotations

import math
import numpy as np
from manim import *

config.pixel_width = 1000
config.pixel_height = 600
config.frame_width = 10.0
config.frame_height = 6.0
config.frame_rate = 30
config.transparent = True

FONT = "Noto Sans CJK SC"
IS_EN = {is_en!r}
DURATION = {float(duration):.3f}
SHOTS = {payload_json}

C_RED = "#FF5A6E"
C_MINT = "#34E8B8"
C_GOLD = "#FFD166"
C_WHITE = "#F8FAFC"
C_MUTED = "#B8C7E0"
C_PANEL = "#091126"
C_BORDER = "#4E6899"


def label_text(text: str, size: float = 28, color=C_WHITE, weight=BOLD, max_w: float | None = None) -> Text:
    mob = Text(str(text), font=FONT, font_size=size, color=color, weight=weight)
    if max_w is not None and mob.width > max_w:
        mob.scale(max_w / mob.width)
    return mob


def pill_badge(
    text: str,
    size: float = 24,
    text_color=C_WHITE,
    fill_color=C_PANEL,
    fill_opacity: float = 0.92,
    stroke_color=C_BORDER,
    stroke_width: float = 2.2,
    pad_x: float = 0.24,
    pad_y: float = 0.13,
    max_w: float | None = None,
) -> VGroup:
    inner_max = (max_w - pad_x * 2) if max_w is not None else None
    lbl = label_text(text, size=size, color=text_color, weight=BOLD, max_w=inner_max)
    bg = RoundedRectangle(
        width=lbl.width + pad_x * 2,
        height=lbl.height + pad_y * 2,
        corner_radius=0.14,
        fill_color=fill_color,
        fill_opacity=fill_opacity,
        stroke_color=stroke_color,
        stroke_width=stroke_width,
    )
    lbl.move_to(bg.get_center())
    return VGroup(bg, lbl)


def wrap_line(text: str, limit: int) -> str:
    s = str(text or "").strip()
    if len(s) <= limit:
        return s
    if IS_EN:
        words = s.split()
        lines, cur = [], ""
        for w in words:
            cand = f"{{cur}} {{w}}".strip()
            if len(cand) <= limit or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return "\\n".join(lines[:2])
    return s[:limit] + "\\n" + s[limit : limit * 2]


class AutoSkyExplain(Scene):
    def setup(self):
        self._t = 0.0

    def go(self, *anims, run_time: float = 0.55, rate_func=smooth):
        rt = max(0.12, float(run_time))
        self.play(*anims, run_time=rt, rate_func=rate_func)
        self._t += rt

    def sync_to(self, target_t: float):
        dt = float(target_t) - self._t
        if dt > 0.04:
            self.wait(dt)
            self._t += dt

    def construct(self):
        stage = RoundedRectangle(
            width=9.6,
            height=5.65,
            corner_radius=0.30,
            fill_color=C_PANEL,
            fill_opacity=0.54,
            stroke_color=C_BORDER,
            stroke_opacity=0.45,
            stroke_width=1.8,
        )
        self.go(FadeIn(stage), run_time=0.40)

        active = VGroup()
        for idx, shot in enumerate(SHOTS):
            t0 = float(shot["start"])
            t1 = float(shot["end"])
            dur = max(1.2, t1 - t0)
            kind = str(shot.get("kind") or "flow").lower()
            title = str(shot.get("title") or "").strip()
            labels = [str(x).strip() for x in (shot.get("labels") or []) if str(x).strip()][:3]
            if not labels:
                labels = ["Observe", "Analyze", "Act"] if IS_EN else ["观察", "判断", "行动"]
            narration = str(shot.get("narration") or "").strip()

            self.sync_to(max(self._t, t0))
            if len(active) > 0:
                self.go(FadeOut(active, shift=UP * 0.18), run_time=min(0.35, dur * 0.14))
                self.remove(active)
                active = VGroup()

            hdr = pill_badge(
                title or (f"Point {{idx + 1:02d}}" if IS_EN else f"要点 {{idx + 1:02d}}"),
                size=28 if not IS_EN else 25,
                text_color=C_GOLD,
                fill_color="#1B1609",
                stroke_color=C_GOLD,
                stroke_width=2.4,
                pad_x=0.30,
                pad_y=0.11,
                max_w=8.6,
            ).to_edge(UP, buff=0.36)

            group = VGroup(hdr)
            self.go(FadeIn(hdr, shift=DOWN * 0.12), run_time=min(0.42, dur * 0.18))

            if kind == "comparison_split" and len(labels) >= 2:
                left_b = pill_badge(
                    labels[0], size=30 if not IS_EN else 26, text_color=C_RED,
                    fill_color="#2D0C16", stroke_color=C_RED, stroke_width=2.8,
                    pad_x=0.30, pad_y=0.22, max_w=3.7,
                ).move_to(np.array([-1.95, 0.05, 0.0]))
                right_b = pill_badge(
                    labels[1], size=30 if not IS_EN else 26, text_color=C_MINT,
                    fill_color="#082824", stroke_color=C_MINT, stroke_width=2.8,
                    pad_x=0.30, pad_y=0.22, max_w=3.7,
                ).move_to(np.array([1.95, 0.05, 0.0]))
                sep_sym = label_text("⊥" if ("dim" in title.lower() or "维度" in title) else "≠", size=50, color=C_GOLD).move_to(np.array([0.0, 0.05, 0.0]))

                self.go(
                    FadeIn(left_b, shift=RIGHT * 0.2),
                    FadeIn(right_b, shift=LEFT * 0.2),
                    run_time=min(0.55, dur * 0.20),
                )
                self.go(
                    left_b.animate.move_to(np.array([-2.42, 0.05, 0.0])),
                    right_b.animate.move_to(np.array([2.42, 0.05, 0.0])),
                    FadeIn(sep_sym, scale=1.5),
                    run_time=min(0.60, dur * 0.22),
                )
                group.add(left_b, right_b, sep_sym)
                if len(labels) >= 3:
                    foot = pill_badge(
                        labels[2], size=24 if not IS_EN else 22, text_color=C_WHITE,
                        fill_color="#0D1C3A", stroke_color=C_MINT, stroke_width=2.4,
                        pad_x=0.32, pad_y=0.13, max_w=7.8,
                    ).to_edge(DOWN, buff=0.45)
                    self.go(FadeIn(foot, shift=UP * 0.16), run_time=min(0.45, dur * 0.16))
                    group.add(foot)

            elif kind == "question_triad" and len(labels) >= 2:
                card_l = RoundedRectangle(width=4.0, height=2.25, corner_radius=0.20, fill_color="#082421", fill_opacity=0.88, stroke_color=C_MINT, stroke_width=2.6).move_to(np.array([-2.20, -0.05, 0.0]))
                card_r = RoundedRectangle(width=4.0, height=2.25, corner_radius=0.20, fill_color="#2A0D16", fill_opacity=0.88, stroke_color=C_RED, stroke_width=2.6).move_to(np.array([2.20, -0.05, 0.0]))
                t_l = label_text(wrap_line(labels[0], 14 if IS_EN else 8), size=28 if not IS_EN else 24, color=C_MINT, max_w=3.4).move_to(card_l)
                t_r = label_text(wrap_line(labels[1], 14 if IS_EN else 8), size=28 if not IS_EN else 24, color=C_RED, max_w=3.4).move_to(card_r)
                self.go(FadeIn(card_l, shift=RIGHT * 0.2), FadeIn(t_l), run_time=min(0.55, dur * 0.22))
                self.go(FadeIn(card_r, shift=LEFT * 0.2), FadeIn(t_r), run_time=min(0.55, dur * 0.22))
                group.add(card_l, card_r, t_l, t_r)
                if len(labels) >= 3:
                    foot = pill_badge(labels[2], size=23, text_color=C_GOLD, fill_color="#201806", stroke_color=C_GOLD, stroke_width=2.2, max_w=7.8).to_edge(DOWN, buff=0.38)
                    self.go(FadeIn(foot, shift=UP * 0.14), run_time=min(0.40, dur * 0.15))
                    group.add(foot)

            elif kind == "cycle" and len(labels) >= 2:
                wing_l = RoundedRectangle(width=3.85, height=2.35, corner_radius=0.22, fill_color="#2A1219", fill_opacity=0.88, stroke_color=C_GOLD, stroke_width=2.8).move_to(np.array([-2.30, -0.25, 0.0]))
                wing_r = RoundedRectangle(width=3.85, height=2.35, corner_radius=0.22, fill_color="#092623", fill_opacity=0.88, stroke_color=C_MINT, stroke_width=2.8).move_to(np.array([2.30, -0.25, 0.0]))
                wl_t = label_text(wrap_line(labels[0], 14 if IS_EN else 8), size=30 if not IS_EN else 25, color=C_GOLD, max_w=3.3).move_to(wing_l)
                wr_t = label_text(wrap_line(labels[1], 14 if IS_EN else 8), size=30 if not IS_EN else 25, color=C_MINT, max_w=3.3).move_to(wing_r)
                core = VGroup(
                    Circle(radius=0.36, color=C_GOLD, stroke_width=3.0, fill_color="#1A1506", fill_opacity=0.96),
                    label_text("+", size=34, color=C_GOLD),
                ).move_to(np.array([0.0, -0.25, 0.0]))
                self.go(FadeIn(wing_l, shift=RIGHT * 0.25), FadeIn(wl_t), run_time=min(0.55, dur * 0.22))
                self.go(FadeIn(wing_r, shift=LEFT * 0.25), FadeIn(wr_t), FadeIn(core, scale=0.6), run_time=min(0.60, dur * 0.24))
                group.add(wing_l, wing_r, wl_t, wr_t, core)
                if len(labels) >= 3:
                    foot = pill_badge(labels[2], size=24, text_color=C_WHITE, fill_color="#0D1C3A", stroke_color=C_GOLD, stroke_width=2.4, max_w=7.8).to_edge(DOWN, buff=0.36)
                    self.go(FadeIn(foot, shift=UP * 0.14), run_time=min(0.40, dur * 0.15))
                    group.add(foot)

            else:
                # Flow / multi-step luminous track with animated light pulse
                n = len(labels)
                xs = np.linspace(-3.0, 3.0, n) if n > 1 else [0.0]
                palette = [C_RED, C_GOLD, C_MINT]
                fills = ["#2A0E17", "#261E08", "#082824"]
                nodes = []
                arrows = []
                for i_n, lab in enumerate(labels):
                    col = palette[i_n % len(palette)]
                    fl = fills[i_n % len(fills)]
                    box = pill_badge(
                        lab, size=27 if not IS_EN else 23, text_color=C_WHITE,
                        fill_color=fl, stroke_color=col, stroke_width=2.6,
                        pad_x=0.26, pad_y=0.22, max_w=2.65 if n == 3 else 3.8,
                    ).move_to(np.array([xs[i_n], -0.10, 0.0]))
                    nodes.append(box)
                for i_n, box in enumerate(nodes):
                    self.go(FadeIn(box, scale=0.90), run_time=min(0.36, dur * 0.14))
                    group.add(box)
                    if i_n + 1 < len(nodes):
                        arr = Arrow(box.get_right() + RIGHT * 0.06, nodes[i_n + 1].get_left() + LEFT * 0.06, color=C_GOLD, stroke_width=3.6, buff=0, max_tip_length_to_length_ratio=0.25)
                        self.go(GrowArrow(arr), run_time=min(0.28, dur * 0.10))
                        arrows.append(arr)
                        group.add(arr)
                if len(nodes) >= 2:
                    pulse_dot = Dot(nodes[0].get_bottom() + DOWN * 0.35, radius=0.10, color=C_MINT)
                    rail = Line(nodes[0].get_bottom() + DOWN * 0.35, nodes[-1].get_bottom() + DOWN * 0.35, color=C_MINT, stroke_width=2.4, stroke_opacity=0.65)
                    self.go(Create(rail), FadeIn(pulse_dot), run_time=min(0.35, dur * 0.12))
                    self.go(pulse_dot.animate.move_to(nodes[-1].get_bottom() + DOWN * 0.35), run_time=min(0.75, dur * 0.24))
                    group.add(rail, pulse_dot)

            # Concise key-takeaway footer when narration differs from title and space permits
            if narration and len(labels) < 3:
                excerpt = wrap_line(narration, 38 if IS_EN else 20)
                sub_lbl = label_text(excerpt, size=20 if IS_EN else 22, color=C_MUTED, weight=NORMAL, max_w=8.6).to_edge(DOWN, buff=0.38)
                self.go(FadeIn(sub_lbl, shift=UP * 0.10), run_time=min(0.35, dur * 0.12))
                group.add(sub_lbl)

            active = group
            self.sync_to(max(self._t, t1 - 0.38))

        self.sync_to(DURATION)
'''


def _render_sky_script(script_path: Path, scene: str, cache_dir: Path, target_fps: int,
                       *, timeline_path: Path | None = None) -> Path | None:
    manim = _manim_bin()
    if not manim or not script_path.is_file():
        return None
    fingerprint = hashlib.sha256()
    inputs = [script_path, Path(__file__).with_name("manim_kit.py")]
    if "robotfilm.semantic_sky" in script_path.read_text(encoding="utf-8"):
        inputs.append(Path(__file__).with_name("semantic_sky.py"))
    if timeline_path is not None:
        inputs.append(timeline_path)
    for source in inputs:
        fingerprint.update(hashlib.sha256(source.read_bytes() if source.is_file() else b"").digest())
    fingerprint.update(f"|{scene}|{target_fps}".encode("utf-8"))
    digest = fingerprint.hexdigest()[:12]
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_mov = cache_dir / f"{scene}_{digest}.mov"
    if cached_mov.is_file() and cached_mov.stat().st_size > 0:
        return cached_mov
    media_dir = cache_dir / f"_media_{digest}"
    command = [
        manim,
        "render",
        "--transparent",
        "--format=mov",
        "--fps",
        str(target_fps),
        "--media_dir",
        str(media_dir),
        str(script_path),
        scene,
    ]
    env = dict(os.environ)
    project_root = str(Path(__file__).resolve().parent.parent)
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{project_root}{os.pathsep}{existing_pp}" if existing_pp else project_root
    done = subprocess.run(command, check=False, timeout=600, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        from vagent.orchestrator import ToolRenderError
        stderr_tail = (done.stderr or done.stdout or "").strip()[-1800:]
        raise ToolRenderError(
            f"manim render failed (exit {done.returncode}) for {script_path.name}:{scene}",
            stderr_tail=stderr_tail,
            script_path=script_path,
        )
    rendered = sorted(
        p for p in media_dir.rglob(f"{scene}.mov")
        if "partial_movie_files" not in p.parts
    )
    if not rendered:
        return None
    shutil.copy2(rendered[-1], cached_mov)
    shutil.rmtree(media_dir, ignore_errors=True)
    return cached_mov


def _render_auto_sky(
    cache_dir: Path,
    target_fps: int,
    lang: str,
    timeline: dict | None,
    storyboard: dict | None,
) -> Path | None:
    if not timeline or not timeline.get("shots"):
        return None
    tl_shots = timeline.get("shots") or []
    sb_shots = {int(s.get("id", i + 1)): s for i, s in enumerate((storyboard or {}).get("shots", []))}
    has_diagrams = bool(sb_shots) or any(s.get(f"diagram_{lang}") or s.get("diagram") for s in tl_shots)
    if not has_diagrams:
        return None
    shots_data = []
    for idx, s in enumerate(tl_shots):
        sid = int(s.get("id", idx + 1))
        src = sb_shots.get(sid, s)
        diag = _diagram_for(src, lang) or _diagram_for(s, lang)
        nar = str(src.get("narration_en" if lang == "en" else "narration") or s.get("narration") or "")
        shots_data.append({
            "id": sid,
            "start": float(s.get("start", 0.0)),
            "end": float(s.get("end", 0.0)),
            "kind": str(diag.get("kind") or "flow"),
            "title": str(diag.get("title") or ""),
            "labels": [str(x) for x in (diag.get("labels") or [])][:3],
            "narration": nar,
        })
    # Merge consecutive identical diagrams so they stay on screen across short cuts.
    merged: list[dict] = []
    for item in shots_data:
        signature = (item["kind"], item["title"], tuple(item["labels"]))
        if merged and signature == (
            merged[-1]["kind"], merged[-1]["title"], tuple(merged[-1]["labels"])
        ):
            merged[-1]["end"] = item["end"]
            if item.get("narration"):
                merged[-1]["narration"] = item["narration"]
        else:
            merged.append(dict(item))
    shots_data = merged
    duration = float(timeline.get("duration") or (shots_data[-1]["end"] if shots_data else 0.0))
    if duration <= 0.5:
        return None
    cache_dir.mkdir(parents=True, exist_ok=True)
    auto_script = cache_dir / f"auto_sky_{lang}.py"
    auto_script.write_text(_auto_sky_scene_source(shots_data, lang, duration), encoding="utf-8")
    try:
        return _render_sky_script(auto_script, "AutoSkyExplain", cache_dir, target_fps)
    except (OSError, subprocess.SubprocessError):
        return None


def _render_sky_with_recovery(
    *,
    folder: Path,
    script_path: Path,
    scene: str,
    cache_dir: Path,
    target_fps: int,
    lang: str,
    timeline: dict | None,
    storyboard: dict | None,
) -> Path | None:
    """Render bespoke Manim sky script with bounded surgical repair -> AutoSky -> Cairo fallback."""
    from vagent import config as configmod
    from vagent.orchestrator import ToolRenderError, ToolUnavailableError, execute_with_recovery, route_script
    from vagent.repair import deterministic_manim_repair, llm_surgical_repair

    narration_text = ""
    if storyboard and storyboard.get("shots"):
        narration_text = "\n".join(
            str(s.get("narration_en" if lang == "en" else "narration") or s.get("narration") or "")
            for s in storyboard["shots"]
        )
    decision = route_script(narration_text or script_path.stem, lang=lang)

    def _run_bespoke(_tool, _attempt):
        if not _manim_bin():
            raise ToolUnavailableError("manim binary not found")
        if not script_path.is_file():
            raise ToolUnavailableError(f"bespoke Manim script missing: {script_path}")
        timeline_name = "timeline_en.json" if lang == "en" else "timeline.json"
        rendered = _render_sky_script(
            script_path, scene, cache_dir, target_fps, timeline_path=folder / timeline_name,
        )
        if not rendered or not rendered.is_file():
            raise ToolRenderError(f"Manim produced no output video for {script_path}:{scene}", script_path=script_path)
        return rendered

    def _run_auto(_tool, _attempt):
        if not _manim_bin():
            raise ToolUnavailableError("manim binary not found")
        rendered = _render_auto_sky(cache_dir, target_fps, lang, timeline, storyboard)
        if not rendered or not rendered.is_file():
            raise RuntimeError("AutoSkyExplain fallback produced no video")
        return rendered

    def _run_cairo_fallback(_tool, _attempt):
        return None

    def _repair_sky(ctx):
        # First try fast offline deterministic repair (missing imports, overflow font scaling)
        outcome = deterministic_manim_repair(ctx)
        if outcome.applied:
            return outcome
        # Opt-in bounded LLM surgical patch when explicitly enabled
        if os.environ.get("VAGENT_ENABLE_LLM_REPAIR", "").lower() in {"1", "true", "yes"}:
            return llm_surgical_repair(ctx, configmod.load())
        return outcome

    report = execute_with_recovery(
        decision,
        {
            decision.primary_tool.name: _run_bespoke,
            "manim_auto_sky": _run_auto,
            "cairo_native_stage": _run_cairo_fallback,
        },
        repair_fn=_repair_sky,
        script_path=script_path,
        max_repair_rounds=2,
    )
    trace_path = folder / "robot2" / "review" / f"sky_recovery_{lang}.json"
    try:
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        payload = report.model_dump()
        if isinstance(payload.get("artifact"), Path):
            payload["artifact"] = str(payload["artifact"])
        trace_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    return report.artifact if isinstance(report.artifact, Path) else None


def prepare_sky_overlay(
    folder: Path,
    beats,
    lang: str,
    fps: int = 30,
    timeline: dict | None = None,
    storyboard: dict | None = None,
) -> dict | None:
    """Resolve and cache a continuous transparent sky overlay (dual-engine: ``hyperframes`` | ``manim``).

    Resolution order:
    1. Explicit ``SKY_OVERLAY`` (preferred) or ``MANIM_SKY_OVERLAY`` (legacy-compatible) in ``robot2/beats.py``.
       Supports ``engine: "hyperframes"`` (HTML5 + CSS Glassmorphism + GSAP Spring Physics + HFKit, ~5x faster)
       and ``engine: "manim"`` (math curves, geometric topology, custom fable vector animation).
    2. Automatic sky generator when ``MANIM_AUTO`` / ``MANIM_SKY_AUTO`` / ``SKY_AUTO`` is enabled,
       routing via ``SKY_ENGINE`` (``"hyperframes"`` | ``"manim"`` | ``"auto"``).
    """
    raw = getattr(beats, "SKY_OVERLAY", None)
    if raw is None:
        raw = getattr(beats, "MANIM_SKY_OVERLAY", None)
    spec = None
    explicit_disabled = False
    if isinstance(raw, dict) and raw:
        if lang in raw and isinstance(raw[lang], dict):
            spec = dict(raw[lang])
        elif "default" in raw and isinstance(raw["default"], dict):
            spec = dict(raw["default"])
        elif any(k in raw for k in ("script", "video", "html", "engine")):
            spec = dict(raw)
        if spec and spec.get("enabled") is False:
            explicit_disabled = True
            spec = None
    if explicit_disabled:
        return None

    is_cycles = str(getattr(beats, "ACTOR", "") or "").strip().lower() == "cycles_lakeside"
    default_y = 265 if is_cycles else 385
    default_h = 560 if is_cycles else 600
    target_fps = int((spec or {}).get("fps", fps) or fps)
    ov_w = int(round(float((spec or {}).get("width", 1000) or 1000)))
    ov_h = int(round(float((spec or {}).get("height", default_h) or default_h)))
    cache_dir = folder / "robot2" / "manim" / f"sky_{lang}"
    hf_cache_dir = folder / "robot2" / "hf_sky" / f"sky_{lang}"
    video_path: Path | None = None
    resolved_engine = "manim"

    def _spec_engine(sp: dict | None) -> str:
        if not sp:
            return ""
        eng = str(sp.get("engine") or "").strip().lower()
        if eng in {"hyperframes", "hf", "html", "grace"}:
            return "hyperframes"
        if eng in {"manim", "py", "python"}:
            return "manim"
        if sp.get("html"):
            return "hyperframes"
        scr = str(sp.get("script") or "").strip().lower()
        if scr.endswith(".html") or scr.endswith(".htm"):
            return "hyperframes"
        if scr.endswith(".py"):
            return "manim"
        return ""

    def _run_hf_sky(sp: dict | None) -> Path | None:
        from .hf_sky_stage import build_hf_sky_html, render_hf_sky_overlay

        duration = float((timeline or {}).get("duration") or 0.0)
        if duration <= 0.5 and timeline and timeline.get("shots"):
            duration = max(float(s.get("end", 0.0)) for s in timeline["shots"])
        duration = max(1.0, duration)

        html_ref = (sp or {}).get("html") or (
            (sp or {}).get("script") if str((sp or {}).get("script") or "").lower().endswith((".html", ".htm")) else None
        )
        if html_ref:
            html_path = Path(str(html_ref))
            if not html_path.is_absolute():
                html_path = folder / html_path
        else:
            if not timeline or not timeline.get("shots"):
                return None
            hf_cache_dir.mkdir(parents=True, exist_ok=True)
            html_path = hf_cache_dir / f"auto_hf_sky_{lang}.html"
            t_style = str((sp or {}).get("transitions") or "hybrid")
            world_theme = str((sp or {}).get("world_theme") or "").strip().lower()
            if not world_theme:
                try:
                    from .speech_driver import resolve_episode_world_theme

                    world_theme = resolve_episode_world_theme(timeline, beats_mod, folder)
                except Exception:
                    world_theme = "midnight_forest"
            html_src = build_hf_sky_html(
                timeline,
                storyboard,
                lang,
                width=ov_w,
                height=ov_h,
                transition_style=t_style,
                world_theme=world_theme,
            )
            html_path.write_text(html_src, encoding="utf-8")

        return render_hf_sky_overlay(
            html_path=html_path,
            cache_dir=hf_cache_dir,
            duration=duration,
            fps=target_fps,
            width=ov_w,
            height=ov_h,
        )

    explicit_eng = _spec_engine(spec)

    if spec and spec.get("video"):
        cand = Path(spec["video"])
        if not cand.is_absolute():
            cand = folder / cand
        if cand.is_file():
            video_path = cand
            resolved_engine = explicit_eng or "video"
    elif explicit_eng == "hyperframes":
        resolved_engine = "hyperframes"
        try:
            video_path = _run_hf_sky(spec)
        except (OSError, RuntimeError, subprocess.SubprocessError):
            video_path = None
        if not video_path and timeline and timeline.get("shots"):
            # Graceful fallback to Manim AutoSky if Chrome/HFKit fails
            resolved_engine = "manim"
            video_path = _render_auto_sky(cache_dir, target_fps, lang, timeline, storyboard)
    elif spec and spec.get("script"):
        resolved_engine = "manim"
        script_path = Path(spec["script"])
        if not script_path.is_absolute():
            script_path = folder / script_path
        scene = str(spec.get("scene") or "SkyExplainFull")
        video_path = _render_sky_with_recovery(
            folder=folder,
            script_path=script_path,
            scene=scene,
            cache_dir=cache_dir,
            target_fps=target_fps,
            lang=lang,
            timeline=timeline,
            storyboard=storyboard,
        )
    elif (
        bool(getattr(beats, "SKY_AUTO", getattr(beats, "MANIM_SKY_AUTO", getattr(beats, "MANIM_AUTO", True))))
        and timeline
        and timeline.get("shots")
    ):
        sky_eng_cfg = str(getattr(beats, "SKY_ENGINE", "") or "").strip().lower()
        if sky_eng_cfg == "auto":
            from .hf_sky_stage import recommend_sky_engine

            joined = "\n".join(str(s.get("narration") or "") for s in timeline.get("shots") or [])
            chosen = recommend_sky_engine(joined)
        elif sky_eng_cfg in {"hyperframes", "hf", "html"}:
            chosen = "hyperframes"
        else:
            chosen = "manim"

        if chosen == "hyperframes":
            resolved_engine = "hyperframes"
            try:
                video_path = _run_hf_sky(spec)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                video_path = None
        if not video_path:
            resolved_engine = "manim"
            video_path = _render_auto_sky(cache_dir, target_fps, lang, timeline, storyboard)

    if not video_path or not video_path.is_file():
        return None

    spec = spec or {}
    return {
        "video": video_path,
        "engine": resolved_engine,
        "x": float(spec.get("x", 40)),
        "y": float(spec.get("y", default_y)),
        "width": float(spec["width"]) if spec.get("width") is not None else 1000.0,
        "height": float(spec["height"]) if spec.get("height") is not None else float(default_h),
        "alpha": float(spec.get("alpha", 1.0)),
        "fps": float(target_fps),
        "start_offset": float(spec.get("start_offset", 0.0)),
    }


def extract_overlay_frame(video_path: Path, timestamp: float) -> bytes | None:
    """Extract a single RGBA PNG frame from a transparent overlay video at ``timestamp``."""
    t = max(0.0, float(timestamp))
    try:
        res = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                f"{t:.3f}",
                "-i",
                str(video_path),
                "-vframes",
                "1",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "-",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        return res.stdout if res.stdout else None
    except (OSError, subprocess.SubprocessError):
        return None
