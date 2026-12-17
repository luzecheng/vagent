"""Full 150-second (2m30s) 4-act 3D silent comedy choreography for 《第 1 集：巨无霸橡果》.

Run via Blender:
  blender -b --factory-startup --disable-autoexec -P episode.py -- <project_dir> lookdev
  blender -b --factory-startup --disable-autoexec -P episode.py -- <project_dir> save
  blender -b --factory-startup --disable-autoexec -P episode.py -- <project_dir> render [start_f] [end_f]
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from math import cos, pi, sin, sqrt
from pathlib import Path

import bpy as b
from mathutils import Euler, Vector as V

sys.path.insert(0, str(Path(__file__).resolve().parent))

from assets import (
    AliSquirrel,
    DeadpanPigeon,
    GiantAcorn,
    PondFish,
    TAU,
    build_park_world,
    clamp,
    configure_eevee_metal,
    lerp,
    smootherstep,
    smoothstep,
    spring_impulse,
)

DURATION_S = 150.0
RENDER_FPS = 15  # Classic animated 2s cadence (15 unique poses/s -> exported cleanly at 30 fps)
EXPORT_FPS = 30
TOTAL_RENDER_FRAMES = int(round(DURATION_S * RENDER_FPS))  # 2250 frames

# 30-shot storyboard table (synchronized with sound.py & project.py)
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

# Lookdev inspection timestamps (16 iconic beats spanning all 4 acts)
LOOKDEV_TIMES = [
    2.5, 7.5, 15.5, 20.0,
    28.0, 33.0, 42.0, 52.0,
    58.0, 66.0, 76.5, 86.4,
    95.0, 105.0, 112.0, 119.0,
    125.5, 128.0, 137.8, 142.0, 147.0,
]


def aim_camera(cam, eye: tuple[float, float, float], target: tuple[float, float, float], lens: float = 40.0, roll: float = 0.0):
    cam.location = V(eye)
    direction = V(target) - V(eye)
    if direction.length < 1e-5:
        direction = V((0.0, 1.0, 0.0))
    quat = direction.to_track_quat("-Z", "Y")
    eul = quat.to_euler()
    eul.rotate_axis("Z", roll)
    cam.rotation_euler = eul
    cam.data.lens = lens


def blink_pulse(t: float, center: float, half_w: float = 0.11) -> float:
    d = abs(t - center)
    if d >= half_w:
        return 0.0
    u = 1.0 - d / half_w
    return u * u * (3.0 - 2.0 * u)


def place_cylinder_between(obj, p0: V, p1: V, radius: float = 0.024):
    diff = p1 - p0
    length = diff.length
    if length < 1e-4:
        obj.location = (0, 0, -10)
        return
    obj.location = (p0 + p1) * 0.5
    obj.rotation_euler = diff.to_track_quat("Z", "Y").to_euler()
    obj.scale = (radius / 0.022, radius / 0.022, length)


def reset_props(ali: AliSquirrel, pigeon: DeadpanPigeon, acorn: GiantAcorn, fish: PondFish, park: dict):
    """Reset transient deformations & world positions before evaluating time t."""
    ali.root.location = (0.0, -2.0, 0.0)
    ali.root.rotation_euler = (0.0, 0.0, 0.0)
    ali.root.scale = (1.0, 1.0, 1.0)
    ali.body.location = (0.0, 0.0, 0.24)
    ali.body.rotation_euler = (0.0, 0.0, 0.0)
    ali.body.scale = (1.0, 1.0, 1.0)
    ali.belly.scale = (0.125, 0.118, 0.145)
    ali.head.rotation_euler = (0.0, 0.0, 0.0)
    ali.arm_l.rotation_euler = (0.0, 0.0, 0.0)
    ali.arm_r.rotation_euler = (0.0, 0.0, 0.0)
    ali.leg_l.rotation_euler = (0.0, 0.0, 0.0)
    ali.leg_r.rotation_euler = (0.0, 0.0, 0.0)
    ali.tail.rotation_euler = (0.0, 0.0, 0.0)
    ali.tail.scale = (1.0, 1.0, 1.0)
    ali.cap.location = (0.0, 0.012, 0.165)
    ali.cap.rotation_euler = (-0.10, 0.12, 0.0)
    ali.cap.scale = (1.0, 1.0, 1.0)
    ali.cap_water.scale = (0.001, 0.001, 0.001)
    ali.set_expression()

    # Pigeon off-stage by default until Act 2 Round 3
    pigeon.root.location = (4.5, 1.2, 6.5)
    pigeon.root.rotation_euler = (0.0, 0.0, 0.0)
    pigeon.body.rotation_euler = (0.0, 0.0, 0.0)
    pigeon.head.rotation_euler = (0.0, 0.0, 0.0)
    pigeon.wing_l.rotation_euler = (0.0, 0.0, 0.0)
    pigeon.wing_r.rotation_euler = (0.0, 0.0, 0.0)
    pigeon.foot_l.rotation_euler = (0.0, 0.0, 0.0)
    pigeon.foot_r.rotation_euler = (0.0, 0.0, 0.0)
    pigeon.set_blink(0.0)

    # Giant acorn hanging from treetop branch at (0.05, 0.0, 5.10)
    acorn.root.location = (0.05, 0.0, 5.10)
    acorn.root.rotation_euler = (0.0, 0.0, 0.0)
    acorn.nut.rotation_euler = (0.0, 0.0, 0.0)
    acorn.sparkle.scale = (0.001, 0.001, 0.001)

    # Fish hidden until Act 4
    fish.root.location = (0.0, 0.0, -10.0)
    fish.root.scale = (0.001, 0.001, 0.001)
    fish.tail.rotation_euler = (0.0, 0.0, 0.0)

    # Park interactive props defaults
    park["tree"].rotation_euler = (0.0, 0.0, 0.0)
    park["trash_lid"].location = (1.75, -0.55, 0.88)
    park["trash_lid"].rotation_euler = (0.0, 0.0, 0.0)
    park["banana"].location = (1.75, -0.55, -5.0)
    park["banana"].scale = (0.001, 0.001, 0.001)
    park["bench"].location = (-1.35, -0.55, 0.34)
    park["bench"].rotation_euler = (0.0, 0.0, 0.0)
    park["boulder"].location = (-2.65, -0.55, 0.28)
    park["bungee"].location = (0.0, 0.0, -10.0)
    park["statue"].rotation_euler = (0.0, 0.0, 0.0)
    park["statue"].location = (0.0, 0.0, 1.30)
    park["water_jet"].scale = (0.001, 0.001, 0.001)
    park["vm"].rotation_euler = (0.0, 0.0, -0.25)
    for c in park["cans"]:
        c.location = (1.85, 16.0, -5.0)
    park["splash"].scale = (0.001, 0.001, 0.001)
    for r in park["ripples"]:
        r.scale = (0.001, 0.001, 0.001)
    for bub in park["bubbles"]:
        bub.location = (0.0, 25.6, -5.0)


def eval_scene(t: float, ali: AliSquirrel, pigeon: DeadpanPigeon, acorn: GiantAcorn, fish: PondFish, park: dict, cam):
    reset_props(ali, pigeon, acorn, fish, park)

    # Gentle ambient acorn sway while hanging (0..86.2s)
    if t < 86.2:
        acorn.root.rotation_euler = (0.04 * sin(t * 1.9), 0.06 * cos(t * 1.5), 0.0)

    # =========================================================================
    # ACT 1: OPENING — DISCOVERING THE GIANT ACORN (0.0 - 22.0s)
    # =========================================================================
    if t < 5.0:
        # S01: Sunny park wide push-in to Ali's big fluffy tail
        u = smootherstep(0.0, 5.0, t)
        ali.root.location = (0.0, -2.0, 0.0)
        ali.root.rotation_euler = (0.0, 0.0, 2.35)  # 3/4 back showing huge tail!
        ali.tail.rotation_euler = (0.0, 0.16 * sin(t * 4.5), 0.12 * cos(t * 3.0))
        ali.head.rotation_euler = (0.05 * sin(t * 3.0), 0.0, -0.35)
        aim_camera(cam, (lerp(-2.2, -0.85, u), lerp(-6.2, -3.55, u), lerp(2.1, 0.72, u)), (0.0, lerp(-0.5, -1.9, u), lerp(1.2, 0.42, u)), lens=lerp(34, 46, u))

    elif t < 10.0:
        # S02: Medium close-up — Ali proudly grooming his giant fluffy tail
        lt = t - 5.0
        ali.root.location = (0.0, -2.0, 0.0)
        ali.root.rotation_euler = (0.0, 0.0, 0.75)
        groom = sin(lt * 7.5)
        ali.arm_l.rotation_euler = (1.1 + 0.35 * groom, 0.45, 0.6)
        ali.arm_r.rotation_euler = (0.9 - 0.35 * groom, -0.45, -0.5)
        ali.tail.rotation_euler = (0.12, 0.22 * sin(lt * 5.0), 0.25)
        fluff = 1.0 + 0.14 * smoothstep(2.2, 2.7, lt) * (1.0 - 0.3 * smoothstep(3.2, 4.5, lt))
        ali.tail.scale = (fluff, fluff, fluff)
        ali.head.rotation_euler = (0.08 * sin(lt * 4.0), 0.12 * sin(lt * 2.5), -0.25)
        ali.set_expression(blink_l=0.45, blink_r=0.45, smile=1.15, mouth_open=0.2)
        aim_camera(cam, (-0.55, -3.28, 0.62), (0.05, -1.95, 0.42), lens=50.0)

    elif t < 13.0:
        # S03: Golden glint hits Ali's face; he squints & slowly looks way up!
        lt = t - 10.0
        ali.root.location = (0.0, -2.0, 0.0)
        ali.root.rotation_euler = (0.0, 0.0, 0.22)
        look_up = smootherstep(0.6, 2.5, lt)
        ali.head.rotation_euler = (lerp(-0.05, 0.72, look_up), 0.0, 0.0)
        squint = smoothstep(0.0, 0.5, lt) * (1.0 - smoothstep(1.4, 2.2, lt))
        ali.set_expression(blink_l=0.65 * squint, blink_r=0.65 * squint, mouth_open=0.2 + 0.45 * look_up, smile=0.4)
        aim_camera(cam, (-0.28, -2.92, 0.55), (0.0, -2.0, 0.48), lens=56.0)

    elif t < 18.0:
        # S04: Dramatic low-angle whip-zoom up to the sparkling Giant Acorn at treetop!
        lt = t - 13.0
        u = smootherstep(0.2, 3.8, lt)
        acorn.sparkle.scale = (1.0 + 0.28 * sin(lt * 9.0), 1.0, 1.0 + 0.28 * sin(lt * 9.0))
        acorn.sparkle.rotation_euler = (0.0, lt * 1.4, 0.0)
        eye = (lerp(-0.9, -0.35, u), lerp(-3.6, -1.45, u), lerp(1.6, 4.75, u))
        tgt = (0.05, 0.0, lerp(4.2, 5.05, u))
        aim_camera(cam, eye, tgt, lens=lerp(32, 62, u))

    elif t < 22.0:
        # S05: Starry eyes + drool -> slurp back -> adjust yellow cap -> thump chest!
        lt = t - 18.0
        ali.root.location = (0.0, -2.0, 0.0)
        ali.root.rotation_euler = (0.0, 0.0, 0.10)
        if lt < 1.8:
            # Starry eyes & drool!
            ali.head.rotation_euler = (0.42, 0.0, 0.0)
            dr = smoothstep(0.2, 1.4, lt)
            ali.set_expression(starry=1.0, drool=dr, mouth_open=0.75, smile=0.9)
        elif lt < 2.8:
            # Slurp drool back & adjust yellow cap!
            u = smoothstep(1.8, 2.3, lt)
            ali.head.rotation_euler = (lerp(0.42, 0.05, u), -0.08 * u, 0.0)
            ali.arm_r.rotation_euler = (2.1 * sin(u * pi), -0.3, -0.3)
            ali.cap.rotation_euler = (-0.10 - 0.14 * u, 0.12 - 0.18 * u, 0.0)
            ali.set_expression(starry=1.0 - u, drool=0.0, smile=1.1, mouth_open=0.25, brow_tilt=-0.18 * u)
        else:
            # Confident double chest thump!
            thump = abs(sin((lt - 2.8) * pi * 2.5))
            ali.arm_l.rotation_euler = (1.15 + 0.35 * thump, 0.65, 0.4)
            ali.arm_r.rotation_euler = (1.15 + 0.35 * thump, -0.65, -0.4)
            ali.body.scale = (1.0 + 0.08 * thump, 1.0, 1.0 - 0.05 * thump)
            ali.set_expression(smile=1.25, mouth_open=0.35, brow_tilt=-0.22)
        aim_camera(cam, (-0.18, -3.02, 0.56), (0.0, -2.0, 0.45), lens=54.0)

    # =========================================================================
    # ACT 2 ROUND 1: CLIMBING THE TREE -> STUCK IN FORK -> TRASH CAN (22.0 - 44.0s)
    # =========================================================================
    elif t < 26.0:
        # S06: Cartoon spin-out & full-speed dash to oak trunk
        lt = t - 22.0
        ali.root.rotation_euler = (0.0, 0.0, pi)  # facing +Y toward tree
        if lt < 1.3:
            # Spinning legs in place!
            ali.root.location = (0.0, -2.0, 0.0)
            ali.body.rotation_euler = (0.38, 0.0, 0.0)
            ali.leg_l.rotation_euler = (1.1 * sin(lt * 28.0), 0, 0)
            ali.leg_r.rotation_euler = (-1.1 * sin(lt * 28.0), 0, 0)
            ali.arm_l.rotation_euler = (-0.8 * sin(lt * 28.0), 0, 0)
            ali.arm_r.rotation_euler = (0.8 * sin(lt * 28.0), 0, 0)
        else:
            u = smoothstep(1.3, 3.8, lt)
            y = lerp(-2.0, 0.12, u)
            hop = abs(sin(lt * 16.0)) * 0.14
            ali.root.location = (0.0, y, hop)
            ali.body.rotation_euler = (0.45, 0.0, 0.0)
            ali.leg_l.rotation_euler = (0.95 * sin(lt * 22.0), 0, 0)
            ali.leg_r.rotation_euler = (-0.95 * sin(lt * 22.0), 0, 0)
        aim_camera(cam, (-2.6, lerp(-2.2, -0.5, smoothstep(1.3, 4.0, lt)), 0.72), (0.0, lerp(-1.8, 0.2, smoothstep(1.3, 4.0, lt)), 0.45), lens=42.0)

    elif t < 30.0:
        # S07: Rapid vertical scramble up the oak trunk toward the V-fork!
        lt = t - 26.0
        u = smootherstep(0.0, 3.9, lt)
        z = lerp(0.25, 2.02, u)
        ali.root.location = (0.0, 0.18, z)
        ali.root.rotation_euler = (-1.35, 0.0, pi)  # clinging vertically against front of trunk
        cy = sin(lt * 22.0)
        ali.arm_l.rotation_euler = (1.4 + 0.55 * cy, 0.35, 0)
        ali.arm_r.rotation_euler = (1.4 - 0.55 * cy, -0.35, 0)
        ali.leg_l.rotation_euler = (0.65 * cy, 0, 0)
        ali.leg_r.rotation_euler = (-0.65 * cy, 0, 0)
        ali.tail.rotation_euler = (-0.5, 0.3 * cy, 0)
        aim_camera(cam, (-1.65, -2.2, lerp(0.6, 1.5, u)), (0.0, 0.45, z + 0.15), lens=42.0)

    elif t < 36.0:
        # S08: WEDGED TIGHT right between the V-fork limbs! Round cream belly facing camera, puffed cheeks & flailing legs!
        lt = t - 30.0
        jiggle = sin(lt * 20.0) * 0.035
        ali.root.location = (0.0, 0.56, 2.22 + jiggle)
        ali.root.rotation_euler = (0.22, 0.0, 0.12)  # front facing camera so round belly & puffed face read cleanly!
        sq = 1.0 + 0.22 * abs(sin(lt * 9.0))
        ali.belly.scale = (0.165 * sq, 0.148, 0.125 / sqrt(sq))
        ali.body.scale = (1.16, 1.08, 0.90)
        ali.leg_l.rotation_euler = (0.85 * sin(lt * 24.0), 0.2, 0)
        ali.leg_r.rotation_euler = (-0.85 * sin(lt * 24.0), -0.2, 0)
        ali.arm_l.rotation_euler = (1.6 + 0.35 * sin(lt * 18.0), 0.5, 0)
        ali.arm_r.rotation_euler = (1.6 - 0.35 * sin(lt * 18.0), -0.5, 0)
        ali.head.rotation_euler = (0.05, 0.12 * sin(lt * 14.0), 0)
        ali.set_expression(puff=1.0, blink_l=0.72, blink_r=0.72, mouth_open=0.1, smile=0.1, brow_tilt=-0.35)
        park["tree"].rotation_euler = (0.0, 0.012 * sin(lt * 16.0), 0.0)
        aim_camera(cam, (-0.35, -1.65, 2.52), (0.0, 0.58, 2.38), lens=44.0)

    elif t < 40.0:
        # S09: Extreme pull -> POP! Champagne-cork slingshot arc across the lawn!
        lt = t - 36.0
        if lt < 1.2:
            # Stretching backwards to pull free
            u = smoothstep(0.0, 1.2, lt)
            ali.root.location = (0.0, lerp(0.42, 0.18, u), 2.18)
            ali.root.rotation_euler = (-0.95, 0.0, pi)
            ali.body.scale = (0.85, 1.35 * (0.8 + 0.4 * u), 0.92)
            ali.set_expression(puff=1.0, blink_l=0.85, blink_r=0.85, brow_tilt=-0.4)
            aim_camera(cam, (-0.95, -1.65, 2.25), (0.0, 0.45, 2.20), lens=48.0)
        else:
            # POP! Flying parabolic arc toward trash can at (1.75, -0.55, 0.85)
            u = clamp((lt - 1.2) / 2.8)
            x = lerp(0.0, 1.75, u)
            y = lerp(0.18, -0.55, u)
            z = lerp(2.18, 0.95, u) + 1.65 * 4.0 * u * (1.0 - u)
            ali.root.location = (x, y, z)
            ali.root.rotation_euler = (u * TAU * 2.2, u * TAU * 1.1, pi * 0.4)
            ali.arm_l.rotation_euler = (2.2, 0.8, 0)
            ali.arm_r.rotation_euler = (2.2, -0.8, 0)
            ali.set_expression(mouth_open=0.95, smile=0.0)
            aim_camera(cam, (-0.6, -4.6, 1.9), (x, y, z), lens=36.0)

    elif t < 44.0:
        # S10: Headfirst inside the trash can! Rump, feet & big fluffy tail sticking straight up out of the rim!
        lt = t - 40.0
        park["trash_lid"].location = (2.35, -0.45, 0.05)
        park["trash_lid"].rotation_euler = (0.25, 0.15, 0.4)
        impact = spring_impulse(lt, freq=7.0, damp=0.28)
        ali.root.location = (1.75, -0.55, 1.12 + 0.05 * impact)
        ali.root.rotation_euler = (pi, 0.10 * impact, 0.55)  # head inside can, rump & kicking feet above rim!
        ali.leg_l.rotation_euler = (0.45 * sin(lt * 6.0) * math.exp(-lt * 0.6), 0, 0)
        ali.leg_r.rotation_euler = (-0.45 * sin(lt * 6.0) * math.exp(-lt * 0.6), 0, 0)
        wag = 0.28 * sin(max(0.0, lt - 1.4) * 5.0) * smoothstep(1.3, 1.8, lt)
        ali.tail.rotation_euler = (-1.15, wag, 0.0)  # tail sticking up & flopping over rim!
        aim_camera(cam, (0.75, -2.95, 1.15), (1.75, -0.55, 0.88), lens=40.0)

    # =========================================================================
    # ACT 2 ROUND 2: BENCH SEESAW BACKFIRE -> TRASH LID CLANG! (44.0 - 68.0s)
    # =========================================================================
    elif t < 49.0:
        # S11: Ali climbs out with banana peel on yellow cap, flings it off, fierce determination!
        lt = t - 44.0
        park["trash_lid"].location = (2.32, -0.45, 0.05)
        park["trash_lid"].rotation_euler = (0.25, 0.15, 0.4)
        climb = smootherstep(0.0, 1.6, lt)
        ali.root.location = (lerp(1.75, 1.15, climb), lerp(-0.55, -0.95, climb), lerp(0.55, 0.0, climb))
        ali.root.rotation_euler = (0.0, 0.0, 0.35)
        if lt < 2.4:
            park["banana"].location = (ali.root.location.x, ali.root.location.y, ali.root.location.z + 0.68)
            park["banana"].scale = (1.0, 1.0, 1.0)
            ali.set_expression(blink_l=0.4, blink_r=0.4, smile=0.2)
        else:
            fu = clamp((lt - 2.4) / 0.9)
            park["banana"].location = (ali.root.location.x + 1.4 * fu, ali.root.location.y - 0.5 * fu, 0.68 + 0.5 * fu - 1.1 * fu * fu)
            park["banana"].rotation_euler = (fu * 6.0, fu * 4.0, 0)
            park["banana"].scale = (1.0, 1.0, 1.0) if fu < 1.0 else (0.001, 0.001, 0.001)
            ali.head.rotation_euler = (0.45 * smoothstep(2.6, 3.4, lt), 0.15 * sin(lt * 14.0) * (1.0 - smoothstep(2.4, 3.0, lt)), 0)
            ali.set_expression(brow_tilt=-0.38, smile=0.8, mouth_open=0.2)
        aim_camera(cam, (0.35, -2.75, 0.68), (1.25, -0.85, 0.48), lens=48.0)

    elif t < 55.0:
        # S12: Setting up park bench seesaw + hauling big boulder into position!
        lt = t - 49.0
        park["trash_lid"].location = (1.75, -0.55, 0.88)
        tilt = -0.26 * smoothstep(0.0, 1.5, lt)
        park["bench"].rotation_euler = (0.0, tilt, 0.0)
        bu = smootherstep(1.2, 4.6, lt)
        bx = lerp(-2.45, -2.15, bu)
        bz = lerp(0.28, 1.48, bu)
        park["boulder"].location = (bx, -0.55, bz)
        ali.root.location = (bx + 0.42, -0.55, max(0.0, bz - 0.35))
        ali.root.rotation_euler = (0.0, 0.0, -pi * 0.4)
        ali.arm_l.rotation_euler = (1.5, 0.2, 0)
        ali.arm_r.rotation_euler = (1.5, -0.2, 0)
        ali.set_expression(puff=0.7 * (1.0 - smoothstep(4.6, 5.2, lt)), brow_tilt=-0.2)
        aim_camera(cam, (-1.35, -6.15, 1.55), (-1.45, -0.55, 0.75), lens=30.0)

    elif t < 60.0:
        # S13: Ali stands heroically on lower right end of bench; boulder drops!
        lt = t - 55.0
        park["bench"].rotation_euler = (0.0, -0.26, 0.0)
        ali.root.location = (-0.52, -0.55, 0.16)
        ali.root.rotation_euler = (0.0, 0.0, 0.12)
        ali.arm_l.rotation_euler = (0.65, 0.55, 0.3)
        ali.arm_r.rotation_euler = (0.65, -0.55, -0.3)
        ali.head.rotation_euler = (0.28, 0.0, 0.0)
        ali.set_expression(blink_l=0.85, blink_r=0.85, smile=1.25, mouth_open=0.25)
        if lt < 3.2:
            park["boulder"].location = (-2.18, -0.72, 1.55 + 0.02 * sin(lt * 18.0))
        else:
            du = clamp((lt - 3.2) / 1.8)
            park["boulder"].location = (-2.18, -0.72, lerp(1.55, 0.55, du * du))
        aim_camera(cam, (-1.35, -5.85, 1.35), (-1.35, -0.55, 0.72), lens=30.0)

    elif t < 64.0:
        # S14: Off-center boulder hit -> bench whips SIDEWAYS -> launches trash lid like a frisbee!
        lt = t - 60.0
        if lt < 1.6:
            # Close-up of boulder hitting off-center corner!
            u = smoothstep(0.0, 0.6, lt)
            park["boulder"].location = (-2.38, -0.78, lerp(0.55, 0.28, u))
            park["bench"].rotation_euler = (0.35 * u, lerp(-0.26, 0.18, u), -0.55 * u)
            ali.root.location = (-0.42, -0.55, 0.14)
            aim_camera(cam, (-2.35, -2.65, 0.85), (-2.1, -0.65, 0.42), lens=48.0)
        else:
            # Wide shot: bench swings hard right, whacks trash can, metal lid shoots spinning into the air!
            u = clamp((lt - 1.6) / 2.4)
            park["boulder"].location = (-2.45, -0.82, 0.28)
            park["bench"].rotation_euler = (0.35, 0.22, lerp(-0.55, -1.25, smoothstep(0.0, 0.5, u)))
            park["bench"].location = (lerp(-1.35, -0.65, smoothstep(0.0, 0.4, u)), -0.55, 0.34)
            ali.root.location = (-0.35, -1.35, 0.0)
            ali.set_expression(blink_l=0.9, blink_r=0.9, smile=1.15)
            # Trash lid rockets off trash can (1.75, -0.55, 0.88) in a high spinning arc toward Ali (-0.35, -1.35, 0.68)!
            lu = smoothstep(0.15, 1.0, u)
            lx = lerp(1.75, -0.35, lu)
            ly = lerp(-0.55, -1.35, lu)
            lz = lerp(0.88, 1.35, lu) + 1.3 * 4.0 * lu * (1.0 - lu)
            park["trash_lid"].location = (lx, ly, lz)
            park["trash_lid"].rotation_euler = (0.35 * sin(lt * 10.0), 0.25, lt * 18.0)
            aim_camera(cam, (0.35, -5.2, 1.55), (0.35, -0.85, 0.95), lens=36.0)

    elif t < 68.0:
        # S15: CLANG!! Trash lid slams squarely down on Ali's head! Squashed + dizzy stars!
        lt = t - 64.0
        park["bench"].rotation_euler = (0.35, 0.22, -1.25)
        park["boulder"].location = (-2.45, -0.82, 0.28)
        ali.root.location = (-0.35, -1.35, 0.0)
        ali.root.rotation_euler = (0.0, 0.0, 0.1)
        if lt < 0.55:
            u = lt / 0.55
            park["trash_lid"].location = (-0.35, -1.35, lerp(1.35, 0.52, u * u))
            park["trash_lid"].rotation_euler = (0.0, 0.0, lt * 16.0)
            ali.set_expression(blink_l=0.9, blink_r=0.9, smile=1.2)
        else:
            dt = lt - 0.55
            vib = spring_impulse(dt, freq=9.0, damp=0.22)
            ali.body.scale = (1.18 + 0.12 * abs(vib), 1.18, 0.66 - 0.10 * vib)
            ali.body.location = (0.0, 0.0, 0.17)
            park["trash_lid"].location = (-0.35, -1.35, 0.44 + 0.03 * vib)
            park["trash_lid"].rotation_euler = (0.14 * vib, 0.18 * vib, 0.0)
            ali.set_expression(dizzy=smoothstep(0.2, 0.8, dt), mouth_open=0.4, smile=0.2)
            ali.dizzy_grp.rotation_euler = (0.0, 0.0, dt * 6.5)
        aim_camera(cam, (-0.35, -2.72, 0.55), (-0.35, -1.35, 0.36), lens=50.0)

    # =========================================================================
    # ACT 2 ROUND 3: BUNGEE SWING -> DEADPAN PIGEON BETRAYAL! (68.0 - 92.0s)
    # =========================================================================
    elif t < 73.0:
        # S16: Bungee cord Tarzan swing straight up toward the treetop!
        lt = t - 68.0
        anchor = V((-0.95, 0.15, 5.45))
        u = smootherstep(0.0, 4.8, lt)
        # Swing arc from (-2.4, -1.4, 0.7) -> low dip -> high treetop (-0.48, -0.25, 5.05)
        ang = lerp(-1.15, 0.25, u)
        rad = lerp(4.8, 0.95, u)
        pos = V((lerp(-2.35, -0.48, u), lerp(-1.25, -0.25, u), lerp(0.85, 5.05, u) - 0.9 * sin(u * pi) * (1.0 - u)))
        ali.root.location = pos
        ali.root.rotation_euler = (0.35, -0.35, pi * 0.65)
        ali.arm_l.rotation_euler = (2.3, 0.3, 0)
        ali.arm_r.rotation_euler = (2.3, -0.3, 0)
        ali.set_expression(mouth_open=0.85, smile=1.0)
        place_cylinder_between(park["bungee"], anchor, pos + V((0, 0, 0.28)), radius=0.025)
        aim_camera(cam, (-3.6, -4.4, lerp(1.5, 4.4, u)), (pos.x, pos.y, pos.z), lens=36.0)

    elif t < 79.0:
        # S17: Dreamy slow-mo apex reach toward the glowing Giant Acorn!
        lt = t - 73.0
        u = smootherstep(0.0, 6.0, lt)
        anchor = V((-0.95, 0.15, 5.45))
        pos = V((lerp(-0.56, -0.34, u), -0.22, 4.92 + 0.08 * sin(lt * 1.4)))
        ali.root.location = pos
        ali.root.rotation_euler = (0.15, 0.18, pi * 0.45)  # facing right toward Giant Acorn at (0.05, 0.0, 5.10)
        ali.arm_l.rotation_euler = (1.75 + 0.12 * u, 0.2, -0.3)
        ali.arm_r.rotation_euler = (1.75 + 0.12 * u, -0.2, 0.3)
        ali.head.rotation_euler = (0.18, 0.0, 0.0)
        ali.set_expression(starry=0.9, smile=1.1, mouth_open=0.45)
        acorn.sparkle.scale = (0.9 + 0.25 * sin(lt * 5.0), 0.9, 0.9 + 0.25 * sin(lt * 5.0))
        acorn.sparkle.rotation_euler = (0.0, lt * 1.1, 0.0)
        place_cylinder_between(park["bungee"], anchor, pos + V((0, 0, 0.25)), radius=0.024)
        aim_camera(cam, (-0.25, -1.95, 5.15), (-0.12, -0.08, 5.08), lens=54.0)

    elif t < 84.0:
        # S18: Deadpan Pigeon smoothly glides in, lands beside Giant Acorn, stares blankly at Ali!
        lt = t - 79.0
        anchor = V((-0.95, 0.15, 5.45))
        pos = V((-0.34, -0.22, 4.95))
        ali.root.location = pos
        ali.root.rotation_euler = (0.15, 0.18, pi * 0.45)
        ali.arm_l.rotation_euler = (1.85, 0.2, -0.3)
        ali.arm_r.rotation_euler = (1.85, -0.2, 0.3)
        ali.set_expression(mouth_open=0.35, smile=0.0, brow_tilt=0.22)
        place_cylinder_between(park["bungee"], anchor, pos + V((0, 0, 0.25)), radius=0.024)

        # Pigeon glides in (0..1.8s) and perches right at (0.45, -0.18, 5.26)
        gu = smootherstep(0.0, 1.8, lt)
        pigeon.root.location = (lerp(2.4, 0.44, gu), lerp(0.25, -0.18, gu), lerp(6.0, 5.26, gu))
        pigeon.root.rotation_euler = (0.0, 0.0, -0.78)  # facing left-front toward Ali & camera
        flap = sin(lt * 18.0) * (1.0 - smoothstep(1.3, 1.85, lt))
        pigeon.wing_l.rotation_euler = (0.0, 0.85 * flap, 0.0)
        pigeon.wing_r.rotation_euler = (0.0, -0.85 * flap, 0.0)
        pigeon.head.rotation_euler = (0.0, 0.0, 0.25 * smoothstep(2.0, 2.8, lt))
        pigeon.set_blink(blink_pulse(lt, 3.6, 0.12))
        aim_camera(cam, (0.05, -2.18, 5.28), (0.05, -0.12, 5.22), lens=50.0)

    elif t < 88.0:
        # S19: Tight close-up — Deadpan Pigeon casually lifts right red foot & FLICKS the acorn stem!
        lt = t - 84.0
        anchor = V((-0.95, 0.15, 5.45))
        ali.root.location = (-0.34, -0.22, 4.95)
        ali.root.rotation_euler = (0.15, 0.18, pi * 0.45)
        ali.set_expression(mouth_open=0.55, smile=0.0)
        place_cylinder_between(park["bungee"], anchor, ali.root.location + V((0, 0, 0.25)), radius=0.024)

        pigeon.root.location = (0.44, -0.18, 5.26)
        pigeon.root.rotation_euler = (0.0, 0.0, -0.78)
        # Foot casually lifts up (1.2..2.2s), flicks stem at 2.2s (t=86.2s), lowers calmly (2.6..3.4s)
        lift = smoothstep(1.0, 2.0, lt) * (1.0 - smoothstep(2.5, 3.4, lt))
        flick = smoothstep(2.05, 2.28, lt) * (1.0 - smoothstep(2.35, 2.7, lt))
        pigeon.foot_r.rotation_euler = (1.35 * lift + 0.35 * flick, 0.0, -0.25 * lift)
        pigeon.set_blink(blink_pulse(lt, 3.3, 0.12))

        if lt >= 2.2:
            dt = lt - 2.2
            acorn.root.location = (lerp(0.05, -0.28, clamp(dt / 1.0)), -0.18, 5.10 - 0.5 * 5.2 * dt * dt)
            acorn.root.rotation_euler = (0.0, -dt * 1.8, 0.0)
        aim_camera(cam, (0.25, -2.25, 5.42), (0.25, -0.15, 5.30), lens=44.0)

    elif t < 92.0:
        # S20: BONK! Giant Acorn hits Ali's yellow cap -> 0.5s cartoon hang-time -> plummet!
        lt = t - 88.0
        pigeon.root.location = (0.44, -0.18, 5.26)
        pigeon.root.rotation_euler = (0.0, 0.0, -0.78)
        if lt < 0.6:
            # Acorn falling into Ali's head
            u = lt / 0.6
            ali.root.location = (-0.28, -0.22, 4.95)
            ali.root.rotation_euler = (0.0, 0.0, 0.12)
            acorn.root.location = (-0.28, -0.22, lerp(5.95, 5.56, u * u))
            ali.set_expression(mouth_open=0.7, smile=0.0)
        elif lt < 1.35:
            # BONK + 0.75s classic cartoon mid-air hang-time with flat yellow cap!
            dt = lt - 0.6
            ali.root.location = (-0.28, -0.22, 4.92)
            ali.root.rotation_euler = (0.0, 0.0, 0.12)
            ali.cap.scale = (1.28, 1.28, 0.35)
            ali.body.scale = (1.18, 1.18, 0.78)
            acorn.root.location = (-0.28, -0.22, 5.58 + 0.06 * spring_impulse(dt, 9.0, 0.3))
            ali.set_expression(dizzy=1.0, mouth_open=0.6, smile=0.0)
            ali.dizzy_grp.rotation_euler = (0.0, 0.0, dt * 8.0)
        else:
            # Ali hugs the Giant Acorn tightly and plummets straight down!
            dt = lt - 1.35
            z = max(0.35, 4.92 - 0.5 * 5.8 * dt * dt)
            ali.root.location = (-0.20, 0.25, z)
            ali.root.rotation_euler = (0.35 * dt, 0.25 * dt, 0.1)
            ali.arm_l.rotation_euler = (1.6, 0.5, 0)
            ali.arm_r.rotation_euler = (1.6, -0.5, 0)
            acorn.root.location = (-0.20, 0.02, z + 0.32)
            ali.set_expression(mouth_open=0.95, smile=0.0)
        aim_camera(cam, (-0.35, -2.55, lerp(5.35, 3.2, smoothstep(1.35, 3.8, lt))), (-0.22, -0.1, lerp(5.2, 2.5, smoothstep(1.35, 3.8, lt))), lens=44.0)

    # =========================================================================
    # ACT 3: CLIMAX — CHAIN-REACTION PARK DISASTER! (92.0 - 130.0s)
    # =========================================================================
    elif t < 97.0:
        # S21: Crash onto lawn -> Giant Acorn BOINGS & rolls down +Y stone path like a bowling ball!
        lt = t - 92.0
        if lt < 1.2:
            u = lt / 1.2
            z = lerp(2.8, 0.30, u * u)
            ali.root.location = (0.0, 1.6, z)
            acorn.root.location = (0.0, 1.85, z + 0.12)
            ali.set_expression(mouth_open=0.9, smile=0.0)
        else:
            dt = lt - 1.2
            # Ali sprawled briefly on path, Giant Acorn bounces once then rolls rapidly down +Y!
            ali.root.location = (0.0, 1.6, 0.05)
            ali.root.rotation_euler = (1.45, 0.0, pi)
            ay = 1.85 + 1.05 * dt + 0.18 * dt * dt
            bounce = abs(sin(dt * 4.5)) * 0.72 * math.exp(-dt * 1.1)
            acorn.root.location = (0.0, ay, 0.28 + bounce)
            acorn.root.rotation_euler = (-dt * 4.5, 0.0, 0.0)
        aim_camera(cam, (-2.6, -0.8, 1.55), (0.0, lerp(1.6, 5.2, smoothstep(1.2, 5.0, lt)), 0.55), lens=38.0)

    elif t < 102.0:
        # S22: Low-angle chase! Ali sprints furiously behind the rolling Giant Acorn & leaps!
        lt = t - 97.0
        u = clamp(lt / 5.0)
        ay = lerp(4.2, 7.1, u)
        acorn.root.location = (0.0, ay, 0.28)
        acorn.root.rotation_euler = (-lt * 6.0, 0.0, 0.0)
        ali_y = lerp(2.1, 6.85, smoothstep(0.0, 0.92, u))
        leap = 0.75 * sin(clamp((lt - 3.6) / 1.4) * pi) if lt > 3.6 else abs(sin(lt * 16.0)) * 0.14
        ali.root.location = (0.0, ali_y, leap)
        ali.root.rotation_euler = (0.48 if lt <= 3.6 else 1.05, 0.0, pi)
        ali.leg_l.rotation_euler = (1.0 * sin(lt * 22.0), 0, 0)
        ali.leg_r.rotation_euler = (-1.0 * sin(lt * 22.0), 0, 0)
        ali.arm_l.rotation_euler = (1.6, 0.2, 0)
        ali.arm_r.rotation_euler = (1.6, -0.2, 0)
        ali.set_expression(mouth_open=0.7, smile=0.0, brow_tilt=-0.3)
        aim_camera(cam, (-1.85, ali_y - 2.35, 0.82), (0.0, (ali_y + ay) * 0.5, 0.45), lens=40.0)

    elif t < 108.0:
        # S23: ACORN HOVERBOARD! Clean open stone path (y=6.2 -> 8.6) well before fountain at y=11.2!
        lt = t - 102.0
        ay = lerp(6.2, 8.6, lt / 6.0)
        wobble_x = 0.22 * sin(lt * 4.2)
        acorn.root.location = (wobble_x, ay, 0.28)
        acorn.root.rotation_euler = (-lt * 9.5, 0.0, 0.0)
        ali.root.location = (wobble_x, ay, 0.57)
        ali.root.rotation_euler = (0.18 * sin(lt * 8.0), 0.28 * cos(lt * 6.0), pi)
        ali.leg_l.rotation_euler = (0.95 * sin(lt * 24.0), 0, 0)
        ali.leg_r.rotation_euler = (-0.95 * sin(lt * 24.0), 0, 0)
        ali.arm_l.rotation_euler = (lt * 14.0, 0.55, 0)
        ali.arm_r.rotation_euler = (-lt * 14.0, -0.55, 0)
        ali.cap.rotation_euler = (-0.28, 0.22 * sin(lt * 11.0), 0)
        ali.set_expression(mouth_open=0.92, smile=0.0)
        aim_camera(cam, (-2.25, ay - 0.85, 0.92), (wobble_x, ay + 0.15, 0.62), lens=40.0)

    elif t < 115.0:
        # S24: FOUNTAIN CRASH at y=11.2! Clips fountain statue -> statue topples & giant water jet erupts!
        lt = t - 108.0
        ay = lerp(8.6, 13.8, lt / 7.0)
        ax = 1.15 * sin(clamp((ay - 9.2) / 4.0) * pi)
        acorn.root.location = (ax, ay, 0.28)
        acorn.root.rotation_euler = (-lt * 11.5, 0.0, 0.0)
        ali.root.location = (ax, ay, 0.57)
        ali.root.rotation_euler = (0.22 * sin(lt * 9.0), -0.35 * sin(lt * 5.0), pi)
        ali.leg_l.rotation_euler = (1.0 * sin(lt * 26.0), 0, 0)
        ali.leg_r.rotation_euler = (-1.0 * sin(lt * 26.0), 0, 0)
        ali.arm_l.rotation_euler = (lt * 16.0, 0.6, 0)
        ali.arm_r.rotation_euler = (-lt * 16.0, -0.6, 0)
        ali.set_expression(mouth_open=0.95, smile=0.0)
        if lt >= 2.2:
            dt = lt - 2.2
            fall = smootherstep(0.0, 1.3, dt)
            park["statue"].rotation_euler = (0.0, fall * 1.48, 0.25 * fall)
            park["statue"].location = (-0.75 * fall, 0.0, lerp(1.30, 0.58, fall))
            jet_h = smoothstep(0.15, 0.75, dt) * (1.0 + 0.08 * sin(dt * 18.0))
            park["water_jet"].scale = (1.0, 1.0, max(0.001, jet_h))
        aim_camera(cam, (-4.3, lerp(7.8, 10.6, lt / 7.0), 2.35), (0.15, 11.2, 1.55), lens=32.0)

    elif t < 122.0:
        # S25: VENDING MACHINE CRASH! Tilts sideways & shoots 12 colorful soda cans like a jackpot!
        lt = t - 115.0
        # Keep fountain already crashed behind!
        park["statue"].rotation_euler = (0.0, 1.48, 0.25)
        park["statue"].location = (-0.75, 0.0, 0.58)
        park["water_jet"].scale = (1.0, 1.0, 1.0)

        ay = lerp(13.4, 19.2, lt / 7.0)
        ax = 1.15 * sin(clamp((ay - 13.5) / 5.0) * pi)
        acorn.root.location = (ax, ay, 0.28)
        acorn.root.rotation_euler = (-lt * 13.0, 0.0, 0.0)
        ali.root.location = (ax, ay, 0.57)
        ali.root.rotation_euler = (0.25, 0.35 * sin(lt * 10.0), pi)
        ali.leg_l.rotation_euler = (1.0 * sin(lt * 28.0), 0, 0)
        ali.leg_r.rotation_euler = (-1.0 * sin(lt * 28.0), 0, 0)
        ali.arm_l.rotation_euler = (lt * 18.0, 0.65, 0)
        ali.arm_r.rotation_euler = (-lt * 18.0, -0.65, 0)
        ali.set_expression(mouth_open=0.95, smile=0.0)

        if lt >= 2.5:
            dt = lt - 2.5
            tilt = smootherstep(0.0, 0.85, dt)
            park["vm"].rotation_euler = (0.18 * tilt, 0.52 * tilt, -0.25)
            for idx, c in enumerate(park["cans"]):
                vx = -1.1 - 0.55 * (idx % 4)
                vy = 0.8 + 0.65 * (idx % 3) - 0.4 * (idx // 4)
                vz = 2.6 + 0.45 * (idx % 5)
                cx = 1.55 + vx * dt
                cy = 15.8 + vy * dt
                cz = max(0.08, 1.0 + vz * dt - 0.5 * 6.8 * dt * dt)
                c.location = (cx, cy, cz)
                c.rotation_euler = (dt * (7 + idx), dt * (5 + idx * 0.7), 0)
            # One soda can bonks Ali's yellow cap at dt ~ 1.8s!
            if 1.6 < dt < 2.2:
                ali.cap.scale = (1.18, 1.18, 0.65)
        aim_camera(cam, (-2.6, ay - 2.6, 1.65), (0.95, max(15.6, ay), 1.05), lens=36.0, roll=0.14)

    elif t < 130.0:
        # S26: LAKESIDE CURB RAMP -> SLOW-MO AIR SILHOUETTE -> HUGE MUSHROOM SPLASH!
        lt = t - 122.0
        park["vm"].rotation_euler = (0.18, 0.52, -0.25)
        # Deadpan pigeon watching calmly from a lakeside edge perch
        pigeon.root.location = (2.8, 22.3, 0.45)
        pigeon.root.rotation_euler = (0.0, 0.0, 1.05)

        if lt < 2.2:
            # Racing up lakeside ramp (y = 19.2 -> 22.0)
            u = lt / 2.2
            ay = lerp(19.2, 22.1, u)
            az = 0.28 + 0.22 * smoothstep(0.65, 1.0, u)
            acorn.root.location = (0.0, ay, az)
            acorn.root.rotation_euler = (-lt * 15.0, 0.0, 0.0)
            ali.root.location = (0.0, ay, az + 0.29)
            ali.root.rotation_euler = (0.3, 0.0, pi)
            ali.set_expression(mouth_open=1.0, smile=0.0)
            aim_camera(cam, (-3.4, 20.5, 1.35), (0.0, ay + 0.8, 0.8), lens=36.0)
        elif lt < 5.0:
            # Dramatic 1.5s slow-mo mid-air freeze then fast plunge into lake!
            u = (lt - 2.2) / 2.8
            # Slow down near peak (u ~ 0.45)
            air_u = u - 0.14 * sin(u * TAU)
            ay = lerp(22.1, 25.6, air_u)
            az = lerp(0.55, -0.45, air_u) + 2.35 * 4.0 * air_u * (1.0 - air_u)
            acorn.root.location = (-0.25, ay + 0.35, az - 0.15)
            acorn.root.rotation_euler = (-air_u * 8.0, 0.4, 0.0)
            ali.root.location = (0.25, ay - 0.15, az + 0.18)
            ali.root.rotation_euler = (air_u * 4.5, air_u * 2.5, pi * 0.7)
            ali.arm_l.rotation_euler = (2.4, 0.8, 0)
            ali.arm_r.rotation_euler = (2.4, -0.8, 0)
            ali.set_expression(mouth_open=1.0, smile=0.0)
            aim_camera(cam, (-4.8, 23.8, 1.65), (0.0, ay, max(0.5, az)), lens=36.0)
        else:
            # SPLASH!! Giant mushroom water column erupts!
            dt = lt - 5.0
            acorn.root.location = (0.0, 25.6, -1.6)
            ali.root.location = (0.0, 25.6, -1.6)
            sp = smoothstep(0.0, 0.45, dt) * (1.0 - 0.65 * smoothstep(1.4, 3.0, dt))
            park["splash"].scale = (max(0.001, 1.15 * sp), max(0.001, 1.15 * sp), max(0.001, 1.35 * sp))
            for idx, r in enumerate(park["ripples"]):
                ru = clamp((dt - idx * 0.35) / 2.4)
                r.scale = (1.0 + 5.5 * ru, 1.0 + 5.5 * ru, max(0.001, 1.0 - ru))
            pigeon.set_blink(blink_pulse(dt, 1.8, 0.15))
            aim_camera(cam, (-5.2, 21.8, 2.2), (0.3, 25.2, 1.4), lens=34.0)

    # =========================================================================
    # ACT 4: FINALE — CAREFREE FISH-CAP ENDING! (130.0 - 150.0s)
    # =========================================================================
    elif t < 134.0:
        # S27: Quiet lake ripples + rising bubbles from the center
        lt = t - 130.0
        acorn.root.location = (0.0, 25.6, -1.8)
        ali.root.location = (0.0, 25.6, -1.5)
        for idx, r in enumerate(park["ripples"]):
            ru = (lt * 0.4 + idx * 0.5) % 1.0
            r.scale = (1.0 + 4.5 * ru, 1.0 + 4.5 * ru, max(0.001, 1.0 - ru))
        for idx, bub in enumerate(park["bubbles"]):
            bu = ((lt - idx * 0.45) % 1.8) / 1.8
            if lt > idx * 0.35:
                bub.location = (0.25 * sin(idx * 2.1), 25.6 + 0.25 * cos(idx * 1.7), lerp(-0.5, -0.15, bu))
                s = 0.04 + 0.05 * sin(bu * pi)
                bub.scale = (s, s, s)
        aim_camera(cam, (-2.8, 23.0, 1.25), (0.0, 25.6, -0.15), lens=44.0)

    elif t < 139.0:
        # S28: Two-shot cut — Soggy Ali pops out sad (134..136.5) -> Underwater Acorn sinks to lakebed (136.5..139)!
        lt = t - 134.0
        if lt < 2.5:
            # Soggy Ali pops head up above turquoise lake surface
            u = smootherstep(0.0, 0.85, lt)
            ali.root.location = (0.0, 25.6, lerp(-0.85, -0.36, u))
            ali.root.rotation_euler = (0.0, 0.0, 0.15)
            ali.tail.scale = (0.55, 0.55, 0.85)  # wet matted tail!
            ali.head.rotation_euler = (-0.35 * smoothstep(1.0, 2.0, lt), 0.0, 0.0)
            ali.set_expression(blink_l=0.45, blink_r=0.45, smile=0.0, mouth_open=0.15, brow_tilt=0.35)
            acorn.root.location = (0.0, 25.6, -1.6)
            aim_camera(cam, (-0.35, 24.3, 0.35), (0.0, 25.6, 0.15), lens=54.0)
        else:
            # Underwater shot: Giant Acorn settles gently into the sandy lakebed (submerged deep-blue backdrop!)
            dt = lt - 2.5
            u = smootherstep(0.0, 2.2, dt)
            acorn.root.location = (0.0, 25.6, lerp(-1.55, -2.72, u))
            acorn.root.rotation_euler = (0.35 * u, 0.22 * sin(dt * 2.5), 0.0)
            for idx, bub in enumerate(park["bubbles"]):
                bub.location = (0.2 * sin(idx + dt * 2.0), 25.6, lerp(-2.7, -1.0, ((dt + idx * 0.3) % 1.5) / 1.5))
                bub.scale = (0.045, 0.045, 0.045)
            aim_camera(cam, (-0.95, 23.9, -1.45), (0.0, 25.6, -2.55), lens=44.0)

    elif t < 144.0:
        # S29: On sunny lakeside bank — Yellow cap jiggles, lively ORANGE FISH leaps out of water-filled cap!
        lt = t - 139.0
        ali.root.location = (5.4, 24.5, 0.12)
        ali.root.rotation_euler = (0.0, 0.0, 0.18)
        ali.tail.scale = (0.72, 0.72, 0.92)
        ali.cap.rotation_euler = (0.05 * sin(lt * 16.0), 0.08 * cos(lt * 14.0), 0.0)
        ali.cap_water.scale = (1.0, 1.0, 1.0)  # sparkling water pooling inside cap!

        # Pond fish pops up and splashes happily right atop Ali's yellow cap!
        hop = abs(sin(lt * 7.5)) * 0.12
        fish.root.location = (5.4, 24.5, 0.85 + hop)
        fish.root.rotation_euler = (0.35 * sin(lt * 7.5), 0.2 * cos(lt * 5.0), 0.4 + 0.35 * sin(lt * 4.0))
        fish.root.scale = (1.15, 1.15, 1.15)
        fish.tail.rotation_euler = (0.0, 0.0, 0.55 * sin(lt * 22.0))

        # Ali freezes & looks up slightly in stunned confusion!
        ali.head.rotation_euler = (0.18 * smoothstep(0.6, 1.5, lt), 0.0, 0.0)
        ali.set_expression(mouth_open=0.32, smile=0.0, brow_tilt=0.25)
        aim_camera(cam, (5.2, 23.35, 0.78), (5.4, 24.5, 0.68), lens=54.0)

    else:
        # S30: Staggered comedic double-blink -> HUGE GOOFY BUCK-TOOTHED GRIN -> Happy swagger strut away!
        lt = t - 144.0
        ali.cap_water.scale = (1.0, 1.0, 1.0)
        if lt < 2.2:
            # 1.5s frozen blank stare -> staggered left-then-right blink -> goofy grin erupts at lt=1.6s!
            ali.root.location = (5.4, 24.5, 0.12)
            ali.root.rotation_euler = (0.0, 0.0, 0.18)
            bl = blink_pulse(lt, 0.75, 0.13)
            br = blink_pulse(lt, 1.05, 0.13)  # staggered 0.3s later for comedic timing!
            grin = smoothstep(1.45, 1.85, lt)
            ali.set_expression(blink_l=bl, blink_r=br, smile=1.45 * grin, mouth_open=0.18 + 0.38 * grin)
            hop = abs(sin(lt * 7.5)) * 0.09
            fish.root.location = (5.4, 24.5, 0.84 + hop)
            fish.root.rotation_euler = (0.25 * sin(lt * 7.5), 0.0, 0.4)
            fish.root.scale = (1.15, 1.15, 1.15)
            fish.tail.rotation_euler = (0.0, 0.0, 0.55 * sin(lt * 20.0))
            aim_camera(cam, (5.2, 23.35, 0.76), (5.4, 24.5, 0.65), lens=54.0)
        else:
            # Carefree swagger strut away along sunny lakeside grass balancing the happy jumping fish!
            dt = lt - 2.2
            u = clamp(dt / 3.8)
            sx = lerp(5.4, 8.6, u)
            sy = lerp(24.5, 25.4, u)
            bounce = abs(sin(dt * 8.5)) * 0.09
            ali.root.location = (sx, sy, 0.12 + bounce)
            ali.root.rotation_euler = (0.0, 0.0, -pi * 0.38)  # strutting right-forward!
            ali.body.rotation_euler = (-0.08, 0.14 * sin(dt * 8.5), 0.0)
            ali.leg_l.rotation_euler = (0.75 * sin(dt * 8.5), 0, 0)
            ali.leg_r.rotation_euler = (-0.75 * sin(dt * 8.5), 0, 0)
            ali.arm_l.rotation_euler = (-0.55 * sin(dt * 8.5), 0.35, 0)
            ali.arm_r.rotation_euler = (0.55 * sin(dt * 8.5), -0.35, 0)
            ali.tail.rotation_euler = (0.0, 0.25 * sin(dt * 8.5), 0.0)
            ali.set_expression(smile=1.5, mouth_open=0.52)

            hop = abs(sin(dt * 8.5)) * 0.11
            fish.root.location = (sx, sy, 0.84 + bounce + hop)
            fish.root.rotation_euler = (0.3 * sin(dt * 8.5), 0.0, -pi * 0.35)
            fish.root.scale = (1.15, 1.15, 1.15)
            fish.tail.rotation_euler = (0.0, 0.0, 0.65 * sin(dt * 22.0))
            aim_camera(cam, (4.4, 22.4, 1.05), (lerp(5.6, 8.2, u), 24.9, 0.68), lens=42.0)


def setup_scene():
    for o in list(b.data.objects):
        b.data.objects.remove(o, do_unlink=True)
    for m in list(b.data.materials):
        b.data.materials.remove(m, do_unlink=True)
    for me in list(b.data.meshes):
        b.data.meshes.remove(me, do_unlink=True)
    for w in list(b.data.worlds):
        b.data.worlds.remove(w, do_unlink=True)

    res_x = int(os.environ.get("ACORN_W", "720"))
    res_y = int(os.environ.get("ACORN_H", "1280"))
    samples = int(os.environ.get("ACORN_SAMPLES", "12"))
    configure_eevee_metal(res_x=res_x, res_y=res_y, samples=samples, fps=RENDER_FPS)

    park = build_park_world()
    ali = AliSquirrel()
    pigeon = DeadpanPigeon()
    acorn = GiantAcorn()
    fish = PondFish()

    cam_d = b.data.cameras.new("Acorn_Cam")
    cam_d.clip_start = 0.05
    cam_d.clip_end = 200.0
    cam = b.data.objects.new("Acorn_Cam", cam_d)
    b.context.scene.collection.objects.link(cam)
    b.context.scene.camera = cam
    return ali, pigeon, acorn, fish, park, cam


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(argv) < 2:
        raise SystemExit("Usage: blender -b -P episode.py -- <project_dir> <lookdev|save|render> [start] [end]")
    project = Path(argv[0]).resolve()
    mode = argv[1]

    ali, pigeon, acorn, fish, park, cam = setup_scene()
    s = b.context.scene

    if mode == "save":
        eval_scene(20.0, ali, pigeon, acorn, fish, park, cam)
        out_blend = project / "GiantAcorn.blend"
        out_blend.parent.mkdir(parents=True, exist_ok=True)
        b.ops.wm.save_as_mainfile(filepath=str(out_blend))
        print(f"Saved editable blend: {out_blend}", flush=True)
        return

    if mode == "lookdev":
        ld = project / "build" / "lookdev"
        ld.mkdir(parents=True, exist_ok=True)
        s.render.resolution_x = 360
        s.render.resolution_y = 640
        s.eevee.taa_render_samples = 8
        t0 = time.time()
        for idx, ts in enumerate(LOOKDEV_TIMES):
            eval_scene(ts, ali, pigeon, acorn, fish, park, cam)
            s.render.filepath = str(ld / f"ld_{idx:02d}_t{int(ts):03d}.jpg")
            b.ops.render.render(write_still=True)
        print(f"Lookdev rendered {len(LOOKDEV_TIMES)} frames in {time.time() - t0:.1f}s -> {ld}", flush=True)
        return

    if mode == "render":
        start_f = int(argv[2]) if len(argv) > 2 else 0
        end_f = int(argv[3]) if len(argv) > 3 else TOTAL_RENDER_FRAMES
        frames_dir = project / "build" / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        done = 0
        for f in range(start_f, end_f):
            fp = frames_dir / f"f{f:04d}.jpg"
            if fp.is_file() and fp.stat().st_size > 4000:
                continue
            eval_scene(f / RENDER_FPS, ali, pigeon, acorn, fish, park, cam)
            s.render.filepath = str(fp)
            b.ops.render.render(write_still=True)
            done += 1
            if done % 50 == 0:
                elapsed = time.time() - t0
                rate = done / max(0.1, elapsed)
                rem = (end_f - f - 1) / max(0.01, rate)
                print(f"[{start_f}-{end_f}] frame {f}/{end_f} ({rate:.2f} fps, ~{rem:.0f}s left)", flush=True)
        print(f"Finished range [{start_f}, {end_f}) ({done} new frames) in {time.time() - t0:.1f}s", flush=True)
        return

    raise SystemExit(f"Unknown mode: {mode}")


if __name__ == "__main__":
    main()
