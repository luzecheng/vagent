"""Reusable looks and editable shot direction for new Cinema episodes."""
from __future__ import annotations

import json
import math
from pathlib import Path

from .v2.cache import save

FORMAT = "vagent.cinema.episode/1"
PRODUCTION = "series-cinema/1"
LOOKS = {
    "curly": dict(series="卷卷照相馆", reference="Curly-Cinema-E05-3D-修正版",
                  fps=24, exposure=-.39, mode="gag",
                  asset_lock="5d3c4eb119fd6e6a67060cfb2d846e7ef4ba3c52582ed8ee2c6d693a0d7fc02b",
                  groom=dict(density=1, length=.0048, lay=.32), seed=53),
    "wildheart": dict(series="荒野之心", reference="WildHeart-S01E01-Cinema",
                      fps=30, exposure=0., mode="story"),
}
# These are landmarks, not a fixed shot count, cut length or plot.
ARCS = {
    "gag": {
        "setup": "一个简单任务。观众先看到哪处危险或误会？",
        "attempt": "角色一本正经地动手，哪里第一次出错？",
        "escalation": "补救怎样把事情弄得更糟？让观众看全动作和落点。",
        "payoff": "出乎意料的结果是什么？留时间看角色反应和最后一击。",
    },
    "story": {
        "goal": "角色想要什么？让观众从视线、手势或行动中看到。",
        "obstacle": "什么挡住了他？受挫的那一刻他看见了什么？",
        "choice": "什么让他改变做法？让观众看到犹豫、决定和实际行动。",
        "payoff": "选择带来什么可见的后果？谁有反应？如何呼应开头？",
    },
}


def profile(key):
    if key not in LOOKS:
        raise ValueError("Unknown Cinema series")
    return dict(id=key, width=1280, height=720, samples=2, **LOOKS[key])


def needs_editorial(board):
    return board.get("production") == PRODUCTION and board.get("series") == LOOKS["curly"]["series"]


def create(root: Path, key, episode, *, title=None, mode=None, adventure=False, short_request=None):
    look = profile(key)
    if short_request is not None and (key != "curly" or not short_request.strip()):
        raise ValueError("仅在明确要求卷卷短篇时记录本集原话")
    mode = mode or look["mode"]
    if episode < 1 or mode not in ARCS:
        raise ValueError("Expected a positive episode number and a gag or story arc")
    if not adventure and root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise ValueError(f"Use an empty project folder instead of {root}")
    path = root / ("cinema.json" if adventure else "animation.json")
    if path.exists():
        raise ValueError(f"Keep the existing edit {path}")
    shots = [
        dict(id=f"s{i:02}", beat=beat, prompt=prompt, start=0 if i == 1 else None,
             text="", result="", bridge="")
        for i, (beat, prompt) in enumerate(ARCS[mode].items(), 1)
    ]
    board = dict(format=FORMAT, production=PRODUCTION, series=look["series"], episode=episode,
                 title=f"{look['series']} {episode:02} · {title or '未命名'}", reference=look["reference"],
                 width=look["width"], height=look["height"], fps=look["fps"], samples=look["samples"],
                 light={"exposure": look["exposure"]}, duration=None, mode=mode, premise="",
                 shots=shots)
    if key == "curly":
        board.update(asset_lock=look["asset_lock"], groom=look["groom"], seed=look["seed"])
        board["edition"] = "short" if short_request else "episode"
        if short_request:
            board["short_request"] = short_request.strip()
    if adventure:
        board["source"] = "animation.json"
    save(path, board)
    return path


def read(path):
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def cinema_edit(root, doc):
    """Wild adventure dialogue timing and the directed shot cut can differ."""
    if doc.get("format") == "vagent.wild/1":
        continuity = root / "continuity.json"
        directed = continuity.is_file() and read(continuity).get("production") == PRODUCTION
        if directed and not (root / "cinema.json").is_file():
            raise ValueError("请恢复本集横屏分镜 cinema.json")
        for name in ("cinema.json", "rendered.json"):
            path = root / name
            if path.exists():
                edit = read(path)
                if edit.get("format") == FORMAT:
                    if directed and (edit.get("series"), edit.get("episode")) != (
                        doc.get("series"), doc.get("episode")
                    ):
                        raise ValueError("cinema.json 与本集台词分镜不一致")
                    return edit
                if name == "cinema.json":
                    raise ValueError("Invalid cinema.json")
    return doc


def selected(board):
    key = next((k for k, v in LOOKS.items() if board.get("series") == v["series"]), None)
    if board.get("format") != FORMAT or board.get("production") != PRODUCTION or not key:
        raise ValueError("此分集使用独立导演工程，请按本集制作说明操作。请勿套用其他集的渲染脚本。")
    look = profile(key)
    for field in ("width", "height", "fps", "samples", "reference", "asset_lock", "groom"):
        if field in look and board.get(field) != look[field]:
            raise ValueError(f"{look['series']} · {field} 偏离认可版 {look[field]}")
    if board.get("light") != {"exposure": look["exposure"]}:
        raise ValueError("请沿用本系列的基准曝光")
    return look


def _filled(obj, key, label):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} · 请填写 {key}")
    return value.strip()


def _frame(t, fps, label):
    if type(t) not in (int, float) or not math.isfinite(t) or t < 0:
        raise ValueError(f"{label} · 请填写非负秒数")
    return round(t * fps)


def plan(board):
    """Validate dramatic order, shot handoffs and sample cadence, never score humor."""
    from .metal import selected as is_metal
    if is_metal(board):
        from .metal import scene
        return scene.plan(scene.validate(board))
    from .cinema_ep2.screening import ScreenBoard

    look = selected(board)
    mode = _filled(board, "mode", "故事")
    if mode not in ARCS:
        raise ValueError("请选择 gag 或 story")
    _filled(board, "premise", "一句话讲清这集的笑点或选择")
    shots = board.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("请填写分镜 shots")
    ids, steps, starts = set(), [], []
    fps = look["fps"]
    for i, row in enumerate(shots, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Invalid shot {i}")
        name = _filled(row, "id", str(i))
        if name in ids:
            raise ValueError(f"重复镜号 {name}")
        ids.add(name)
        start = _frame(row.get("start"), fps, name)
        if (not starts and start != 0) or (starts and start <= starts[-1]):
            raise ValueError(f"{name} · 从第零帧开始，每次切镜至少前进一帧")
        starts.append(start)
        for field in ("beat", "text", "result"):
            _filled(row, field, name)
        if i > 1:
            _filled(row, "bridge", f"{name} · 上镜结果如何引出本镜")
        if not steps or steps[-1] != row["beat"]:
            steps.append(row["beat"])
    if steps != list(ARCS[mode]):
        raise ValueError("请按因果顺序展开分镜，每段可以多镜 · " + " → ".join(ARCS[mode]))
    frames = _frame(board.get("duration"), fps, "duration")
    if frames <= starts[-1]:
        raise ValueError("结尾需留出结果和反应的时间")
    ScreenBoard.model_validate(board)
    # Start a fresh exposure on every cut, including odd-numbered frames.
    samples = []
    for row, a, b in zip(shots, starts, [*starts[1:], frames], strict=True):
        stride = 1
        if look["id"] == "wildheart" and row.get("motion") == "quiet" and row.get("action") not in (
            "run", "warn", "chase", "fall"
        ):
            stride = 2
        samples.extend(range(a, b, stride))
    return dict(profile=look, frames=frames, samples=samples)
