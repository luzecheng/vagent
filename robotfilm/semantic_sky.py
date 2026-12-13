"""Narration-timed demonstrations on the transparent Manim stage."""

import math

import numpy as np
from manim import (
    Arrow,
    Circle,
    Create,
    Dot,
    FadeIn,
    FadeOut,
    Line,
    MoveAlongPath,
    Polygon,
    RoundedRectangle,
    Transform,
    VGroup,
    VMobject,
    linear,
)

from robotfilm.manim_kit import C_GOLD, C_MINT, C_WHITE, txt

BLUE = "#80BCFF"
INK = "#122740"


def point(x, y):
    return np.array([x, y, 0.0])


def label(text, y, color=C_WHITE, size=32, width=8.2):
    return txt(text, size, color, max_w=width).move_to(point(0, y))


def path(points, color, width=5):
    return VMobject(color=color, stroke_width=width).set_points_as_corners([point(*p) for p in points])


def runner(x, y, color):
    limbs = [
        [(-0.12, 0.08), (0.04, 0.35), (0.24, 0.20), (0.40, 0.30)],
        [(0.05, 0.33), (-0.08, -0.04), (0.19, -0.19), (0.12, -0.49)],
        [(-0.08, -0.04), (-0.30, -0.28), (-0.54, -0.21)],
    ]
    figure = VGroup(
        Dot(point(0.14, 0.53), radius=0.12, color=color), *(path(segment, color, 7) for segment in limbs)
    )
    return figure.move_to(point(x, y))


def pace(scene, zh, turn, end):
    title = label("同样跑五公里" if zh else "The same five kilometers", 1.74, C_GOLD, 39)
    road = VGroup(*(Line(point(-3.7, y), point(3.7, y), color=BLUE, stroke_width=2) for y in [-0.68, -0.87]))
    finish = path([(1.16, -0.68), (1.16, 0.97), (1.83, 0.77), (1.16, 0.57)], C_GOLD)
    focal = runner(0.54, -0.15, C_GOLD)
    peers = VGroup(*(runner(x, -0.29, BLUE).scale(0.72) for x in [-2.95, -2.0, -1.05]))
    text = label("身边很少有人跑步" if zh else "Few friends run", -1.55)
    scene.go(FadeIn(title), Create(road), Create(finish), FadeIn(focal), run_time=0.45)
    scene.go(FadeIn(peers), FadeIn(text), run_time=0.42)
    scene.sync_to(turn)
    new = label("换到马拉松跑者中" if zh else "Among marathon runners", -1.55, C_MINT)
    scene.go(
        Transform(text, new),
        peers.animate.shift(point(4.57, 0)).set_color(C_MINT),
        run_time=min(1.6, max(0.35, end - turn - 0.6)),
    )
    return VGroup(title, road, finish, focal, peers, text)


def paths(scene, zh, turn, end):
    title = label("同一片森林" if zh else "The same forest", 1.79, C_GOLD, 38)
    trees = VGroup()
    for x, y in [
        (-3.1, 0.95),
        (-2.45, -0.64),
        (-1.6, 0.17),
        (-0.65, 0.95),
        (0.15, -0.8),
        (0.6, 0.34),
        (1.5, -0.67),
        (2.26, 0.86),
        (3.12, -0.63),
    ]:
        tree = Polygon(
            point(x - 0.22, y - 0.26),
            point(x, y + 0.26),
            point(x + 0.22, y - 0.26),
            color="#57CBB0",
            fill_color="#1C615C",
            fill_opacity=0.9,
            stroke_width=2,
        )
        trees.add(tree)
    start = (-3.54, -0.28)
    goal = (3.52, 0.43)
    detour = path(
        [start, (-2.5, 0.58), (-1.48, 1.04), (-0.92, -0.95), (0.17, 0.74), (1.48, 1.10), (2.28, -0.56), goal],
        C_GOLD,
    )
    guide = path([start, (-1.63, -0.34), (-0.12, 0.03), (1.7, -0.06), goal], C_MINT)
    marker = Dot(point(*goal), radius=0.14, color=C_WHITE)
    text = label("自己试错" if zh else "Trial and error", -1.62, C_GOLD)
    scene.go(FadeIn(title), FadeIn(trees), FadeIn(marker), FadeIn(text), run_time=0.42)
    scene.go(Create(detour), run_time=min(3.0, max(0.32, turn - scene._t - 0.1)))
    scene.sync_to(turn)
    new = label("借鉴走过的路" if zh else "Following a guide", -1.62, C_MINT)
    scene.go(detour.animate.set_stroke(opacity=0.36), Transform(text, new), run_time=0.32)
    scene.go(Create(guide), run_time=min(2.0, max(0.32, end - scene._t - 0.6)))
    return VGroup(title, trees, marker, text, detour, guide)


def feedback(scene, zh, turn, end):
    title = label("正反馈" if zh else "Positive feedback", 1.88, C_GOLD, 37)
    words = ["行动", "收获", "动力"] if zh else ["Action", "Reward", "Motivation"]
    centers = [point(-2.55, -0.87), point(0, 0.84), point(2.55, -0.87)]
    nodes = VGroup()
    arrows = VGroup()
    for i, (word, center) in enumerate(zip(words, centers)):
        box = RoundedRectangle(
            width=2.24,
            height=0.88,
            corner_radius=0.24,
            color=BLUE,
            fill_color=INK,
            fill_opacity=1,
            stroke_width=3,
        )
        nodes.add(VGroup(box, label(word, 0, size=29, width=1.94)).move_to(center))
        arrows.add(
            Arrow(
                center,
                centers[(i + 1) % 3],
                buff=1.21 if i == 2 else 0.93,
                color=C_MINT,
                stroke_width=5,
                tip_length=0.18,
            )
        )
    scene.go(FadeIn(title), FadeIn(nodes), run_time=0.42)
    scene.go(Create(arrows[0]), Create(arrows[1]), run_time=0.45)
    scene.sync_to(turn)
    scene.go(Create(arrows[2]), run_time=0.45)
    spark = Dot(radius=0.09, color=C_GOLD)
    for arrow in [arrows[2], arrows[0], arrows[1]]:
        if scene._t + 0.75 > end:
            break
        spark.move_to(arrow.get_start())
        scene.go(
            MoveAlongPath(spark, arrow, rate_func=linear), run_time=min(1.15, (end - scene._t - 0.45) / 3)
        )
    scene.remove(spark)
    return VGroup(title, nodes, arrows)


def connections(scene, zh, turn, terms, gathering=False):
    if gathering:
        title = label("聚会上的焦点" if zh else "Who gets noticed?", 1.82, C_GOLD, 37)
        words = ["第一场", "第二场"] if zh else ["First group", "Second group"]
        for i in range(2):
            labels = [word for when, word in terms if int(when >= turn) == i]
            if labels:
                words[i] = " · ".join(labels[:2])
    else:
        title = label("社会资本" if zh else "Social capital", 1.82, C_GOLD, 37)
        words = ["一个想法", "合作资源"] if zh else ["An idea", "Shared resources"]
    places = [point(3.08 * math.cos(i * math.pi / 3), 1.42 * math.sin(i * math.pi / 3)) for i in range(6)]
    people = VGroup()
    links = VGroup()
    for center in places:
        person = VGroup(
            Dot(point(0, 0.19), radius=0.12, color=BLUE),
            path([(-0.24, -0.20), (-0.15, -0.03), (0.15, -0.03), (0.24, -0.20)], BLUE),
        )
        people.add(person.move_to(center))
        links.add(Line(center * 0.86, center * 0.55, color=C_MINT, stroke_width=3))
    text = label(words[0], 0, C_GOLD, 33, 3.6)
    scene.go(FadeIn(title), FadeIn(people), FadeIn(text), run_time=0.48)
    if gathering:
        scene.go(Create(links), run_time=0.68)
    scene.sync_to(turn)
    change = links.animate.set_color(C_GOLD) if gathering else Create(links)
    scene.go(
        change,
        people.animate.set_color(C_MINT),
        Transform(text, label(words[1], 0, C_MINT, 33, 3.6)),
        run_time=0.64,
    )
    return VGroup(title, people, links, text)


def contrast(scene, act, turn):
    """Reveal both alternatives in place, retaining the first as context."""
    title = label(act["title"], 1.75, C_GOLD, 34)
    divider = Line(point(0, 1.04), point(0, -1.45), color=BLUE, stroke_width=2)
    scene.go(FadeIn(title), Create(divider), run_time=0.33)
    group = VGroup(title, divider)
    for side, terms in enumerate(act["sides"]):
        if side:
            scene.sync_to(turn)
        color = C_MINT if side else BLUE
        stack = VGroup(*(label(term, 0, color, 33, 3.45) for _, term in terms))
        stack.arrange(point(0, -1), buff=0.29).move_to(point(2.06 if side else -2.06, -0.15))
        scene.go(FadeIn(stack, shift=point(0, 0.16)), run_time=0.48)
        group.add(stack)
    return group


def play_demonstration(scene, act):
    start = max(scene._t, act["t_start"] + 0.08)
    end = act["t_end"] - 0.08
    if end - start < 0.95:
        return
    scene.sync_to(start)
    zh = act["lang"] == "zh"
    kind = act["builder"]
    turn = act["turn"] or (start + end) / 2
    turn = min(end - 1.6, max(start + 1.1, turn))
    if kind == "phrase" or end - start < 3.2:
        lines = act.get("terms") or act["lines"][:1]
        if not lines:
            return
        heading = label(act["title"], 1.54, C_GOLD, 32) if act["title"] else VGroup()
        group = VGroup(heading)
        scene.go(FadeIn(heading), run_time=0.28)
        for i, (when, text) in enumerate(lines):
            if max(when, scene._t) > end - 0.68:
                break
            scene.sync_to(when)
            x = (i - (len(lines) - 1) / 2) * 2.85
            node = VGroup(
                label(text, -0.41, size=34, width=2.44 if len(lines) > 1 else 7.8),
                Dot(point(0, 0.33), radius=0.10, color=C_MINT),
            ).shift(point(x, 0))
            if i:
                node.add(Line(point(x - 2.68, 0.33), point(x - 0.17, 0.33), color=BLUE, stroke_width=3))
            scene.go(FadeIn(node, shift=point(0, 0.12)), run_time=0.32)
            group.add(node)
    elif kind == "contrast":
        group = contrast(scene, act, turn)
    elif kind in ("network", "gatherings"):
        group = connections(scene, zh, turn, act.get("terms", []), gathering=kind == "gatherings")
    else:
        builder = {"pace": pace, "paths": paths, "feedback": feedback}[kind]
        group = builder(scene, zh, turn, end)
    scene.fade_out_act(group, before_t=end, run_time=0.30)
