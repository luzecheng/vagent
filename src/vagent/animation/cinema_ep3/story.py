"""Say Cheese… Eventually!  The cut list uses an exact 24fps clock."""

import json
from pathlib import Path
from bisect import bisect_right

SHOTS = [
    (0, "sitting", "雨后，慢慢来照相。卷卷指指嘴角。"),
    (2, "cheese", "笑一个！卷卷越笑越夸张。"),
    (4.5, "deadpan", "慢慢用了整整两秒眨眼。"),
    (6.5, "snack", "啾啾吃完香蕉，脚边落下一块香蕉皮。"),
    (7.5, "beware", "脚跟还在往后退。"),
    (8.125, "skid", "卷卷劈叉，手脚拼命划水。"),
    (9.5, "thump", "站稳了？屁股重重着地。"),
    (10.875, "giggles", "啾啾笑得打了个滚。"),
    (12, "dimple", "慢慢嘴角动了一点。"),
    (13, "idea", "卷卷看着香蕉皮，有主意了！"),
    (14, "mark", "把香蕉皮摆在红地毯正中。"),
    (15.25, "switch", "啾啾拍下连拍开关。"),
    (16.25, "windup", "卷卷越退越远，蹲下，预备！"),
    (18, "dash", "飞奔，尾巴甩到身后。"),
    (19.5, "vault", "纵身转体，瞄准香蕉皮。"),
    (20.5, "sticky", "用力蹭了两下。纹丝不动。"),
    (22.375, "surf", "整条地毯滑走了！"),
    (24, "limbo", "鼻尖擦着横杆滑过。"),
    (25.625, "snag", "卷卷过了，尾巴还在横杆上。"),
    (27, "tether", "越滑越远，卷尾越拉越长。"),
    (29, "help", "啾啾用力拽他，两只脚也跟着打滑。"),
    (30.5, "strain", "对视，屏住呼吸。"),
    (31.25, "release", "尾巴猛缩，卷卷飞了，啾啾原地打转。"),
    (32.25, "dent", "反光布深深陷下去，停！"),
    (33, "rebound", "布面反弹，把卷卷抛向另一边。"),
    (34.125, "rip", "纸屑飞起，卷卷撞穿海滩布景。"),
    (34.75, "strongman", "一身肌肉的卷卷眨了眨眼。咔嚓！"),
    (36, "topple", "布景倒下，把他甩向半空。"),
    (36.75, "somersault", "空中翻腾两周半。"),
    (38, "salute", "双脚落地，冠军亮相。啾啾鼓掌。"),
    (39.75, "pancake", "尾巴慢了半拍，啪叽！"),
    (41, "wreck", "卷卷从一地碎纸里爬起来。"),
    (43, "still", "慢慢依然面无表情。"),
    (44, "deflate", "卷卷泄了气。"),
    (45, "smile", "慢慢的笑容终于追了上来。"),
    (48, "print", "闪光。相纸上印出大大的笑脸。"),
    (50, "thanks", "慢慢伸出手。卷卷感动地伸出爪子。"),
    (51.625, "reach", "手绕过卷卷，捡起了香蕉皮。"),
    (53, "challenge", "慢慢把它放在脚下。"),
    (54.5, "horror", "卷卷和啾啾同时瞪圆了眼。"),
    (55.375, "dive", "慢慢起飞，两位救兵迎头相撞。"),
    (56.5, "listen", "两人循着一连串巨响抬头。"),
    (57.625, "hero", "慢慢张开双臂飞回来。咔嚓！"),
    (59.375, "button", "远处又传来一声巨响。一块香蕉皮飘落。"),
]
FLASHES = (852, 1152, 1404)
CHAPTERS = [
    ("sitting", "微笑"),
    ("beware", "摔跤"),
    ("mark", "助跑"),
    ("surf", "失控"),
    ("wreck", "笑了"),
    ("thanks", "再来"),
]


def plan():
    return dict(
        format="vagent.cinema.episode/1",
        production="cinema-3.1",
        episode=3,
        title="卷卷照相馆 03 · 慢一点，快门！",
        fps=24,
        duration=60,
        width=1280,
        height=720,
        samples=2,
        seed=31,
        asset_lock="5d3c4eb119fd6e6a67060cfb2d846e7ef4ba3c52582ed8ee2c6d693a0d7fc02b",
        light=dict(sun=13, sky=0.56, fill=48, exposure=-0.76),
        groom=dict(density=1, length=0.0048, lay=0.32),
        grade=dict(warmth=0.037, bloom=0.112, vignette=0.098, grain=0.64, droplets=0, seed=31, fps=24),
        action=dict(
            stride=dict(step=0.236, period=1 / 6, stance=0.64, lift=0.104, lag=0.09),
            bounce=dict(restitution=0.93, friction=0.04, gravity=3.2),
            shake=1.0,
            follow=0.12,
            scatter=34,
        ),
        shots=[dict(start=t, id=i, text=s) for t, i, s in SHOTS],
    )


def cut(t):
    i = bisect_right([r[0] for r in SHOTS], t) - 1
    a, name, _ = SHOTS[i]
    b = SHOTS[i + 1][0] if i + 1 < len(SHOTS) else 60
    return name, (t - a) / (b - a)


def init(path):
    root = Path(path)
    (root / "build").mkdir(parents=True, exist_ok=True)
    with (root / "animation.json").open("x") as out:
        json.dump(plan(), out, ensure_ascii=False, indent=2)
    from vagent.qa.motion_review import prepare

    template = Path(__file__).with_name("interaction_plan.json")
    with (root / template.name).open("xb") as out:
        out.write(template.read_bytes())
    prepare(root)
    (root / "script_zh.txt").write_text("\n".join(f"{t:06.3f}  {s}" for t, i, s in SHOTS))


if __name__ == "__main__":
    import sys

    init(sys.argv[1])
