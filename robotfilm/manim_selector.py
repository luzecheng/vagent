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
