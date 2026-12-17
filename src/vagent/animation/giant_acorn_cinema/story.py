"""36-Shot Feature-Grade Screenplay & Single 24fps Master Clock for 《巨无霸橡果 · 大暴走与小金鱼！》.

Pure Python (no bpy dependency) shared by `episode.py`, `sound.py`, and `production.py`.
Follows `vagent.cinema.episode/1` board contract so `cinema_ep2.screening.write_page`
and `vagent animation library` integrate seamlessly alongside `Curly-Cinema-E03`.
"""

from __future__ import annotations

from pathlib import Path

FPS = 24
DURATION_S = 60.0
TOTAL_FRAMES = int(round(DURATION_S * FPS))  # 1440 frames
WIDTH = 1280
HEIGHT = 720

FILM_TITLE = "巨无霸橡果 · 大暴走与小金鱼！"
STUDIO = Path(__file__).resolve().parents[4] / "output" / "Animation-Studio"
CURLY_V2_LIBRARY = STUDIO / "Curly-V2/library"
MO_LIBRARY = STUDIO / "Curly-Cinema-E03/library/Mo"
DEFAULT_OUT_DIR = STUDIO / "GiantAcorn-Cinema-Finale"

# 36 directorial shots strictly preserving Left -> Right screen direction along the downhill park boulevard!
SHOTS = [
    # ACT 1: FALL & BOWLING LAUNCH (0.0 - 8.5s)
    {"id": "park_vista",     "start": 0.00,  "text": "阳光明媚的城市公园林荫道，远方喷泉、贩卖机与碧湖连成一线。"},
    {"id": "sky_fall",       "start": 2.00,  "text": "树梢一声尖啸！戴小黄帽的卷卷抱着巨无霸橡果从天而降！"},
    {"id": "bush_crash",     "start": 3.25,  "text": "砰！连鼠带果一头砸进灌木草坪，树叶漫天飞溅！"},
    {"id": "acorn_launch",   "start": 4.50,  "text": "巨无霸橡果弹性一跳，像巨型保龄球顺着下坡骨碌碌滚走！"},
    {"id": "hat_fix",        "start": 5.75,  "text": "卷卷拔出脑袋推正歪掉的小黄帽，两眼瞪圆看向滚远的巨果。"},
    {"id": "chase_start",    "start": 7.00,  "text": "卷卷压低身姿蓄力蹬地，扬起草屑全速狂追！"},

    # ACT 2: BALANCE-BIKE MOUNT & RUNAWAY SPEED (8.5 - 18.0s)
    {"id": "sprint_track",   "start": 8.50,  "text": "高速横移跟拍！卷卷双腿倒腾如飞，眼看追上滚飞的橡果。"},
    {"id": "dive_miss",      "start": 10.50, "text": "卷卷飞身前扑去抱巨果，指尖擦滑，重心瞬间失控！"},
    {"id": "mount_top",      "start": 11.75, "text": "脚底一滑，整只松鼠竟稳稳踩上了高速滚动的巨无霸橡果顶！"},
    {"id": "balance_wobble", "start": 13.00, "text": "像踩平衡车一样狂蹬找平衡，卷卷张开双臂惊呼连连！"},
    {"id": "pip_escort",     "start": 14.75, "text": "啾啾拍翅俯冲伴飞，歪头围观脚踩巨果狂飙的卷卷！"},
    {"id": "downhill_rush",  "start": 16.25, "text": "下坡陡增，巨果彻底失控飙速，小黄帽檐被狂风吹得翻翘！"},

    # ACT 3: CHAIN DISASTER I — FOUNTAIN SCULPTURE & MO'S ZEN REACTION (18.0 - 29.5s)
    {"id": "mo_zen",         "start": 18.00, "text": "喷泉长椅上，树懒慢慢正闭目养神享受阳光，岁月静好。"},
    {"id": "fountain_ahead", "start": 19.75, "text": "越过古典青铜喷泉，卷卷踩着巨果张大惊恐嘴呼啸直冲而来！"},
    {"id": "fountain_hit",   "start": 21.00, "text": "哐咚！！巨无霸橡果狠狠撞歪青铜喷泉雕塑，水花石屑四溅！"},
    {"id": "geyser_burst",   "start": 22.25, "text": "撞歪的喷泉炸出三米高冲天水柱，连鼠带果被水压顶飞半空！"},
    {"id": "water_launch",   "start": 24.00, "text": "卷卷捂紧小黄帽与巨果穿出彩虹水帘，在广场上空划出大抛物线！"},
    {"id": "mo_blink",       "start": 26.00, "text": "水花雨点洒过长椅，慢慢慢半拍淡定睁眼眨了一下，毫无波澜。"},
    {"id": "reland_speed",   "start": 28.00, "text": "砰！巨果落地弹性二次加速，卷卷精准落回果顶继续狂飙！"},

    # ACT 4: CHAIN DISASTER II — VENDING MACHINE & SODA AVALANCHE (29.5 - 41.5s)
    {"id": "vending_reveal", "start": 29.50, "text": "赛道前方出现一台复古红色自动贩卖机，橱窗汽水罐闪闪发亮！"},
    {"id": "brake_fail",     "start": 31.00, "text": "卷卷拼命后仰刹车却完全刹不住，整张脸被迎面疾风吹变形！"},
    {"id": "vending_smash",  "start": 32.50, "text": "哐啷咣当！！巨果一记全中保龄球直接将自动贩卖机撞得轰然倾倒！"},
    {"id": "soda_avalanche", "start": 34.25, "text": "三十二罐五彩汽水罐像中头奖般倾泻涌出，铺满整条林荫大道！"},
    {"id": "can_surf",       "start": 36.50, "text": "卷卷踩着巨果在滚动的汽水罐洪流上疯狂冲浪漂移，易拉罐漫天叮当！"},
    {"id": "pier_ahead",     "start": 39.00, "text": "前方豁然开朗——木质湖畔栈桥直指碧蓝大湖！啾啾急忙悬停捂眼！"},

    # ACT 5: SKI-JUMP LAUNCH & MEGA LAKE SPLASH (41.5 - 50.0s)
    {"id": "ramp_launch",    "start": 41.50, "text": "脚踩巨果冲上微翘木栈桥，卷卷如跳台滑雪般轰然腾空飞向湖心！"},
    {"id": "hang_time",      "start": 43.00, "text": "经典空中定格！卷卷低头看清湖面，小黄帽悬空慢半拍扣回头上，绝望眨眼！"},
    {"id": "plunge_down",    "start": 45.25, "text": "重力生效！卷卷抱着巨果笔直加速扎向波光粼粼的大湖！"},
    {"id": "mega_splash",    "start": 46.50, "text": "噗通——！！连鼠带果冲进湖里，炸起冲天雪白水柱与层层涟漪！"},
    {"id": "acorn_sink",     "start": 48.25, "text": "浪花回落气泡翻涌，沉重的巨无霸橡果缓缓沉入幽蓝水底。"},

    # ACT 6: OPTIMISTIC FINALE — YELLOW CAP CATCHES LIVE GOLDFISH! (50.0 - 60.0s)
    {"id": "emerge_wet",     "start": 50.00, "text": "哗啦！湿漉漉的卷卷从湖面钻出脑袋，甩甩耳朵正想沮丧叹气。"},
    {"id": "hat_wiggle",     "start": 52.00, "text": "突然头顶的小黄帽扑棱扑棱自己跳了起来！卷卷猛地向上翻眼看帽！"},
    {"id": "fish_reveal",    "start": 53.25, "text": "摘下小黄帽一瞧——帽里兜着一汪清水和一条活蹦乱跳的橘红小金鱼！"},
    {"id": "silly_grin",     "start": 55.25, "text": "小金鱼一跃亲了下鼻尖，卷卷愣住半秒，随即露出标志性缺心眼傻笑！"},
    {"id": "swagger_walk",   "start": 56.75, "text": "卷卷稳稳扣回盛满小鱼的小黄帽，迎着金色夕阳大摇大摆潇洒走开！"},
    {"id": "sunset_finale",  "start": 58.50, "text": "啾啾欢快伴飞，慢慢在湖畔长椅露出暖心大笑，金色落日优雅收尾。"},
]

CHAPTERS = [
    {"start": 0.0,  "title": "第一幕 · 树顶坠落与保龄球启动"},
    {"start": 8.5,  "title": "第二幕 · 踩果当平衡车失控狂飙"},
    {"start": 18.0, "title": "第三幕 · 撞翻喷泉雕塑与慢慢淡定反差"},
    {"start": 29.5, "title": "第四幕 · 轰翻贩卖机与汽水罐冲浪"},
    {"start": 41.5, "title": "第五幕 · 栈桥飞跃与噗通冲进大湖"},
    {"start": 50.0, "title": "第六幕 · 小黄帽兜小鱼与缺心眼傻笑"},
]

# Fast-tracking shots that receive Cinema 3.1 optical edge shutter blur
FAST_SHOTS = {"sprint_track", "downhill_rush", "water_launch", "can_surf", "ramp_launch", "plunge_down"}

# Key dramatic impact & comedy timestamps (in seconds, snapped cleanly to 24fps integer frames)
T_FALL_CRASH = 3.25
T_ACORN_BOUNCE = 4.625
T_HAT_FIX = 6.125
T_CHASE_GO = 7.125
T_MOUNT = 11.75
T_PIP_IN = 14.875
T_FOUNTAIN_HIT = 21.00
T_GEYSER = 22.375
T_MO_BLINK = 26.625
T_RELAND = 28.125
T_VENDING_HIT = 32.50
T_SODA_SPILL = 34.25
T_RAMP_JUMP = 41.625
T_HAT_DROP = 43.875
T_MEGA_SPLASH = 46.50
T_BUBBLES = 48.50
T_EMERGE = 50.25
T_HAT_WIGGLE = 52.125
T_FISH_KISS = 54.50
T_SILLY_GRIN = 55.625
T_SWAGGER = 56.75

# 12 Widescreen Lookdev frames covering ALL 6 acts & every hero prop/character!
LOOKDEV_FRAMES = [
    18,    # 0.75s: Park vista establishing shot (boulevard, fountain, vending machine, lake)
    84,    # 3.50s: Bush crash + Giant Acorn + Sunny Yellow Cap
    148,   # 6.17s: Curly fixing yellow cap + starry determination
    288,   # 12.00s: Curly mounted on Giant Acorn like a balance bike!
    366,   # 15.25s: Pip flying alongside runaway Curly on acorn
    510,   # 21.25s: Fountain sculpture SMASH + spray!
    636,   # 26.50s: Mo the Sloth deadpan bench reaction!
    788,   # 32.83s: Retro Red Vending Machine SMASH!
    858,   # 35.75s: 32 colorful soda cans avalanche + surfing!
    1056,  # 44.00s: Mid-air ski-jump hang-time + floating yellow cap!
    1126,  # 46.92s: MEGA LAKE SPLASH plume!
    1308,  # 54.50s: Hero closeup — Sunny Yellow Cap holding LIVE wiggling Goldfish!
]

# 4 Hero stills exported alongside the movie (matching Curly-Cinema-E03's gallery polish!)
HERO_STILLS = {
    "fountain": 546,   # 22.75s: Geyser burst launching Curly over bronze fountain
    "vending":  840,   # 35.00s: Vending machine toppled + 32 soda cans avalanche
    "splash":   1126,  # 46.92s: Mega splash into sunlit park lake
    "goldfish": 1308,  # 54.50s: Adorable Goldfish leaping in Curly's Sunny Yellow Cap!
}


def shot_at(t: float) -> dict:
    cur = SHOTS[0]
    for s in SHOTS:
        if t >= s["start"] - 1e-6:
            cur = s
        else:
            break
    return cur


def plan(asset_lock: str) -> dict:
    """Return validated `vagent.cinema.episode/1` board dictionary."""
    return {
        "format": "vagent.cinema.episode/1",
        "production": "cinema-3.1-acorn",
        "episode": 1,
        "title": FILM_TITLE,
        "fps": FPS,
        "duration": DURATION_S,
        "width": WIDTH,
        "height": HEIGHT,
        "samples": 3,
        "seed": 77,
        "asset_lock": asset_lock,
        "grade": {
            "warmth": 0.042,
            "bloom": 0.115,
            "vignette": 0.095,
            "grain": 0.55,
            "tracking": 1.0,
            "seed": 77,
            "fps": FPS,
        },
        "shots": SHOTS,
    }
