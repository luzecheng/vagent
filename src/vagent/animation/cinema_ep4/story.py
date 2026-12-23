"""Who's Winking? Cut and cue times use zero-based frames at 24 fps."""

import json
from pathlib import Path
from bisect import bisect_right

SHOTS = [
    (0, "salon", "午后。呼噜来拍照，卷卷鞠躬，呼噜也鞠躬。"),
    (2, "tie", "卷卷整领结，呼噜也动了动红领结。"),
    (3.25, "tilt", "一大一小歪头，啾啾左看看右看看。"),
    (4.5, "finder", "卷卷凑近取景器，闭上一只眼。"),
    (5.375, "wink", "呼噜跟着闭眼。"),
    (6, "proof", "第一张，一只眼。"),
    (7.875, "switch", "卷卷摇头，换一只眼睛。"),
    (9.375, "other", "呼噜也换另一只。"),
    (10, "pair", "第二张，还是一只眼！"),
    (10.875, "duel", "你眨我眨，左右左右，越换越快。"),
    (14.125, "spinning", "啾啾的脑袋快转不过来了。"),
    (15.5, "flop", "扑通。"),
    (16.875, "idea", "卷卷叫醒啾啾，把快门交给她。"),
    (17.875, "handoff", "红气囊交到翅膀里，软管另一头连着相机。"),
    (19, "seat", "卷卷往后一跳，稳稳坐上滑椅。"),
    (20.25, "glide", "蹬地往左，突然探头。"),
    (21.625, "watch", "呼噜脚爪一动不动，只转脑袋。"),
    (22, "reverse", "出其不意，猛冲向右。"),
    (23, "track", "又被发现了。"),
    (23.5, "rally", "左、右、左、右，椅子越滑越快。"),
    (26, "push", "脚蹬木板，用力过猛！"),
    (26.875, "brake", "刹不住了！前面有只器材箱。"),
    (28, "launch", "小轮子停了，摄影师没停。"),
    (29.375, "dive", "一个倒栽葱，扎进羽毛篮。"),
    (30.625, "kick", "一场羽毛雨里，露出两只乱蹬的脚。"),
    (33, "peek", "卷卷倒挂在篮沿，偷偷瞄过去。"),
    (35, "invert", "呼噜歪头，继续歪，歪到完全颠倒。"),
    (37.25, "tease", "卷卷伸舌头。"),
    (38, "copy", "呼噜也伸舌头。"),
    (39, "lightbulb", "卷卷终于发现，呼噜在模仿自己。"),
    (40.125, "escape", "卷卷蓄力，翻出篮子。"),
    (41.75, "shake", "抖掉羽毛，整一整领结。"),
    (42.875, "wide", "卷卷两只眼睛睁得溜圆。呼噜也睁圆了。"),
    (44.25, "signal", "大尾巴轻轻碰啾啾，啾啾捏下气囊。"),
    (45.125, "portrait", "两只眼睛，全都睁着。"),
    (45.5, "keeper", "完美的肖像！"),
    (47.625, "dance", "卷卷高兴得转了一圈。"),
    (49, "echo", "这回呼噜先眨眼，再伸左翅、右翅。卷卷跟着学。"),
    (52, "flight", "呼噜拍拍翅膀飞了起来。卷卷蹲下，一跃而起。"),
    (54.25, "silence", "音乐停住。卷卷还悬在空中，慢慢低头看脚下。"),
    (56.375, "drop", "嗖！卷卷掉出画面。"),
    (56.875, "squeeze", "咣！啾啾吓得捏紧气囊。"),
    (57, "curl", "啾啾跳起，红气囊被挤扁。"),
    (57.125, "print", "最后一次快门。照片里只有飞着的呼噜和一截卷尾巴。"),
    (59, "again", "呼噜低头找卷卷，又把脑袋颠倒过来了。"),
]
CHAPTERS = [
    ("salon", "学样"),
    ("duel", "眨眼"),
    ("seat", "滑椅"),
    ("launch", "飞扑"),
    ("invert", "倒挂"),
    ("wide", "肖像"),
    ("echo", "换你学"),
    ("silence", "悬空"),
    ("print", "彩蛋"),
]
FLASHES = (144, 240, 1092, 1371)
DUEL = (11, 12, 12.75, 13.375, 13.875, 14.25, 14.625, 14.875)
MIRRORS = (1182, 1203, 1224)


def plan():
    return dict(
        format="vagent.cinema.episode/1",
        production="cinema-3.1",
        episode=4,
        title="卷卷照相馆 04 · 到底谁在眨眼？",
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
        action=dict(shake=0.92, copy_frames=9, glide_height=0.79),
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

    prepare(root)
    (root / "script_zh.txt").write_text("\n".join(f"{t:06.3f}  {s}" for t, i, s in SHOTS))


if __name__ == "__main__":
    import sys

    init(sys.argv[1])
