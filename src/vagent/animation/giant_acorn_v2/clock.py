"""Single Integer 30fps Master Clock & Scene Spec for 《巨无霸橡果 · 高空对决 · V2》.

Pure Python (no bpy dependency) so `episode.py` (Blender), `sound.py` (audio),
`production.py` (packaging & QA) all share the exact same integer frame markers.
"""

from __future__ import annotations

from pathlib import Path

FPS = 30
TOTAL_FRAMES = 720
DURATION_S = TOTAL_FRAMES / FPS  # 24.0s

STUDIO = Path(__file__).resolve().parents[4] / "output" / "Animation-Studio"
CURLY_V2_LIBRARY = STUDIO / "Curly-V2/library"
DEFAULT_OUT_DIR = STUDIO / "GiantAcorn-V2"

# Scene boundaries (inclusive start_f, exclusive end_f)
SCENES = [
    {"id": 1, "code": "S01", "start_f": 0,   "end_f": 120, "res": (720, 1280),  "visual": "树冠阳光定场，巨无霸橡果闪光；卷卷树下整理领结蓄势待发", "sound": "叮、领结轻响", "emotion": "curious"},
    {"id": 2, "code": "S02", "start_f": 120, "end_f": 240, "res": (720, 1280),  "visual": "弹力绳蓄力冲顶，卷卷吐舌痴迷伸爪距橡果仅差1.5厘米", "sound": "弹力绳呼啸、轻颤弦音", "emotion": "happy"},
    {"id": 3, "code": "S03", "start_f": 240, "end_f": 360, "res": (720, 1280),  "visual": "啾啾拍翅空降苔藓橡树枝，歪头乖巧啾鸣，卷卷冷汗僵住", "sound": "急刹、振翅、歪头啾鸣", "emotion": "surprised"},
    {"id": 4, "code": "S04", "start_f": 360, "end_f": 510, "res": (720, 1280),  "visual": "f/1.8移焦腹黑挑眉，假动作轻点挑逗与22帧静默停顿后一脚断蒂", "sound": "轻叩、22帧静默、清脆断蒂", "emotion": "suspicious"},
    {"id": 5, "code": "S05", "start_f": 510, "end_f": 630, "res": (1080, 1920), "visual": "原生1080p巨果直击暴击！V2五段级联延迟反应后抱果悬空坠落", "sound": "巨果闷响暴击、级联惊呆、坠落弹跳", "emotion": "shocked"},
    {"id": 6, "code": "S06", "start_f": 630, "end_f": 720, "res": (720, 1280),  "visual": "啾啾向下张望后意外发现脚边迷你小橡果，开心轻啄翘卷毛收尾", "sound": "拍翅、惊喜轻啄、温暖和弦", "emotion": "relieved"},
]

# Exact integer frame beat markers
BEAT_SPARKLE = 18
BEAT_BOWTIE = 74
BEAT_CHEST = 96
BEAT_SWING = 132
BEAT_REACH = 178
BEAT_PIP_IN = 244
BEAT_PIP_LAND = 276
BEAT_CHIRP = 304
BEAT_SWEAT = 318
BEAT_SLY = 374
BEAT_TEASE = 412
BEAT_HOLD_START = 425
BEAT_HOLD_END = 447  # 22-frame silent comedy hold!
BEAT_SNAP = 465
BEAT_LOOKUP = 514
BEAT_BONK = 534

# V2 Authentic 5-Part Cascade Lag integer frames:
CASCADE_EYE_F = BEAT_BONK + 2     # 536 (+2f): eyes pop wide
CASCADE_BROW_F = BEAT_BONK + 4    # 538 (+4f): brows shoot high
CASCADE_MOUTH_F = BEAT_BONK + 6   # 540 (+6f): jaw drops "O"
CASCADE_BODY_F = BEAT_BONK + 8    # 542 (+8f): torso squash recoil
CASCADE_TAIL_F = BEAT_BONK + 12   # 546 (+12f): tail follow-through whip

BEAT_BLINK_L = 544
BEAT_BLINK_R = 550
BEAT_DROP = 555
BEAT_CRASH = 606
BEAT_PIP_PEEK = 638
BEAT_BABY_SPOT = 660
BEAT_BABY_TAP = 678
BEAT_CURL_END = 682
BEAT_FINAL_BLINK = 702

# 8 Native-HD Lookdev frames spanning every act & climax beat
LOOKDEV_FRAMES = [
    24,   # S01: Giant Acorn glistening in emerald canopy
    86,   # S01: Curly beaming & adjusting bowtie below
    196,  # S02: Dreamy golden-hour slow-mo reach + tongue blep
    328,  # S03: OTS standoff — Pip perched & chirping, Curly crystal sweat drop
    412,  # S04: Rack focus sly side-eye + Double-Take tease contact
    466,  # S04: SNAP! Pip's tangerine toe flicks rim, 8 splinters burst, golden curl pops
    546,  # S05 (1080p hero!): BONK + full 5-part cascade lag & staggered blink
    678,  # S06: Finale twist — Pip spots & happily taps tiny Baby Acorn!
]
