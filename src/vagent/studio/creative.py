"""Offline shot treatments and a timed blocking study. Never modify production files."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont


# Match the action before choosing the framing. Explicit direction wins over guesses.
_BEATS = (
    (r"跌|撞|砸|扑空|弹[飞回出直]|反弹|摔|啄在|扎进|出拳|[掉落][进下回]|拔出|俯冲|\b(?:fall|crash|bounce)\w*",
     "impact", "冲击", "先看落点，接触后再收下巴"),
    (r"跳|扑|跃|飞起|腾空|起飞|蹦|跟头|\b(?:jump|leap|vault)\w*", "jump", "腾空", "屈膝蓄力，落地后再抬眼"),
    (r"爬|梯[级顶]|登梯|上梯|\bclimb\w*", "climb", "攀爬", "先到梯前，脚掌交替落稳后再抬头"),
    (r"拿|握|递|放下|抛|抓|拎|捧|挥[网拍]|接过|碰到|托住|拉紧|绷直|拖来|吸住|松手|抬起|伸[爪手出]|抱死|\b(?:hand over|pick up|hold|throw)\w*",
     "contact", "交互", "先看目标，再伸手，接稳才松手"),
    (r"跑|追|冲|逃|(?<!切)走|飞到|甩进|跨过|蹿|折返|步子|落上|往前挪|移[到向]|上升|\b(?:run|chase|walk)\w*",
     "travel", "位移", "视线领先身体，落脚后停稳"),
    (r"低[头下]|俯身|嗅|闻|凑近|\b(?:sniff|inspect)\w*", "inspect", "查探", "先低头再靠近，停一拍确认线索"),
    (r"愣|惊|害怕|发现|回头|抬[眼头]|眨|眯|瞪|抬高|护[鼻头]|转[向头]|睁|闭眼|摇头|转向|眼珠|侧耳|眯眼|竖起|耷拉|刹住|瞥见|\b(?:shock|surpris|worri|discover|reaction)\w*",
     "reaction", "反应", "瞳孔先移，眉毛和头部稍后跟上"),
    (r"讲|例如|说明|比较|解释|喊|开口|指向|\b(?:talk|explain|point|call|howl)\w*",
     "explain", "说明", "先看听众，重音落在指向的物体上"),
)
_RIGHT = re.compile(r"[向往朝画]右|右移|左到右|\bright\b", re.I)
_LEFT = re.compile(r"[向往朝画]左|左移|右到左|\bleft\b", re.I)


def _cue(s, presenter=False):
    for source in (s.get("action"), s.get("beat"), s.get("text"), s.get("mood")):
        for pattern, key, name, acting in _BEATS:
            if source and re.search(pattern, source, re.I):
                return key, name, acting
    if presenter:
        if re.search(r"？|\?|为何|能否|为什么", s.get("text", "")):
            return "question", "设问", "看向观众，句尾眉峰上提，停一拍再转向图解"
        if re.search(r"还是|一边|相比|对比|versus|rather than", s.get("text", ""), re.I):
            return "explain", "对照", "按语序分别示意两侧，在差异最明显的一项停留"
        return "explain", "讲解", "指向图解中心，重音之后收手，视线回到观众"
    return "observe", "观察", "先让观众看清目标，留一拍再转头"


def _side(s):
    for value in (s.get("gaze"), s.get("action"), s.get("text")):
        if _LEFT.search(value or ""):
            return -1
        if _RIGHT.search(value or ""):
            return 1
    return 0


def _variants(s, fps, cue, side):
    frames = s["frames"]
    hold = s.get("hold", 0)
    # Keep active frames intact in the held variant. Reapplying it is idempotent.
    active = frames - hold
    pause = min(max(hold, round(fps * (0.32 if cue == "reaction" else 0.2))), fps * 3600 - active)
    moving = cue in ("travel", "jump", "impact", "climb")
    focus = s.get("gaze") or s.get("prop") or ("画左" if side < 0 else "画右")
    feeling = s.get("mood") or s.get("emotion") or ("惊讶" if cue in ("impact", "reaction") else "专注")
    return [
        dict(name="环境全景", reason="保留完整动作路径和落点" if moving else "交代方位和人物关系",
             patch=dict(zoom=1., pan_x=0., pan_y=0., camera="wide", frames=frames, hold=hold)),
        dict(name="动作中景" if moving else "视线中景",
             reason="为运动方向留空间，检查人物是否出框" if moving else "保留视线指向的一侧，检查眼神能否接住下一镜",
             patch=dict(zoom=1.14 if moving else 1.25, pan_x=round(0.25 * side, 2), pan_y=-.1,
                        camera="medium", gaze=focus, frames=frames, hold=hold)),
        dict(name="反应特写", reason="比较停顿后的表情是否更清楚。注意检查裁切边界和停顿处的声音",
             patch=dict(zoom=1.42, pan_x=0., pan_y=-.3, camera="close", mood=feeling, frames=active+pause, hold=pause)),
    ]


def _handoff(board):
    ledger = board.get("continuity")
    if not isinstance(ledger, dict):
        return "", []
    old, new = ledger.get("previous"), ledger.get("current")
    if not isinstance(old, dict) or not isinstance(new, dict):
        return "", []
    warnings = []
    if type(old.get("id")) is int and type(new.get("id")) is int and old["id"]+1 != new["id"]:
        warnings.append("跨集 · 集号不连续，请核对上集版本")
    if old.get("to") and new.get("from") and old["to"] != new["from"]:
        warnings.append(f"跨集 · 上集结束在{old['to']}，说明如何到达{new['from']}")
    if isinstance(old.get("party"), list) and isinstance(new.get("party"), list):
        for actor in old["party"]:
            if actor not in new["party"]:
                warnings.append(f"跨集 · 请说明同行者{actor}的去向")
    return (f"接上集「{old['handoff']}」" if old.get("handoff") else ""), warnings


def propose(board: dict) -> dict:
    """Generate a reproducible treatment with editable, executable variations."""
    fps, rows = board.get("fps"), board.get("shots")
    if type(fps) is not int or not 1 <= fps <= 120 or not isinstance(rows, list) or not rows:
        raise ValueError("请提供有效帧率和至少一个镜头")
    shots, seen = [], set()
    handoff, warnings = _handoff(board)
    if board.get("estimated"):
        warnings.append("分镜时长来自估算。剪辑前请逐镜核对切点。")
    start, last_side, prev = 0, 0, {}
    for s in rows:
        uid = s.get("id")
        n, hold = s.get("frames"), s.get("hold", 0)
        if (not isinstance(uid, str) or not uid or uid in seen or type(n) is not int or type(hold) is not int
                or not 0 <= hold < n <= fps*3600):
            raise ValueError("需要不重复的镜号，总帧数必须大于非负定格帧数")
        seen.add(uid)
        cue, label, acting = _cue(s, (board.get("video") or "").startswith("robot2"))
        side = _side(s)
        bridge, result = s.get("bridge"), s.get("result")
        checks = []
        if not s.get("text") and not s.get("action"):
            checks.append("补上可见动作或旁白")
        if prev and not bridge:
            if s.get("scene") and prev.get("scene") and s["scene"] != prev["scene"]:
                checks.append("转场后交代新场景方位")
            if side and side == -last_side and s.get("character") == prev.get("character"):
                checks.append("方向反转，核对视线或补转身动作")
            if s.get("prop") and s["prop"] == prev.get("prop"):
                for k in ("character", "hand"):
                    if s.get(k) and prev.get(k) and s[k] != prev[k]:
                        checks.append(f"{s['prop']} 换手或易主，补交接动作")
                        break
            if prev.get("result"):
                checks.append(f"确认接住上一镜的结果「{prev['result'][:56]}」")
        if not result and s.get("beat") in ("choice", "payoff", "escalation"):
            checks.append("补一个观众能看见的后果")
        if cue in ("jump", "impact", "contact") and n-hold < fps * .35:
            checks.append("动作不足 0.35 秒，检查接触点是否清晰")
        if s.get("mood") and s.get("mood") == prev.get("mood") and s.get("action") == prev.get("action"):
            checks.append("连续同表情与动作，检查第二镜是否有新信息")
        warnings.extend(f"{uid} · {check}" for check in checks)
        gaze = s.get("gaze") or s.get("prop") or ("画左" if side < 0 else "画右" if side else "动作目标")
        if prev and s.get("scene") != prev.get("scene"):
            last_side = 0
        predicted_side = side or last_side or 1
        mood = s.get("mood") or s.get("emotion") or ("惊讶" if cue in ("impact", "reaction") else "专注")
        action = s.get("action") or s.get("text") or label
        actor = f"{s['character']}　" if s.get("character") else ""
        shot = dict(id=uid, cue=cue, start=start/fps, duration=n/fps, side=predicted_side,
                    beat=s.get("beat") or label, action=action, mood=mood, gaze=gaze, performance=acting,
                    bridge=bridge or "", result=result or "", checks=checks,
                    brief=f"{s.get('beat') or label} · {actor}{action[:76]}　{mood}，看向{gaze}。{acting}。",
                    variants=_variants(s, fps, cue, predicted_side))
        shots.append(shot)
        start += n
        prev, last_side = s, predicted_side
    beats = "、".join(f"{k} {v} 镜" for k, v in Counter(s["beat"] for s in shots).most_common(4))
    summary = board.get("premise") or rows[0].get("text", "")[:76]
    summary = "　".join(item for item in (summary, handoff) if item)
    return dict(title=board.get("title") or "导演提案", shots=shots, warnings=warnings,
                summary=f"{summary}　{len(shots)} 镜 · {start/fps:.2f} 秒 · {beats}",
                duration=start/fps, fps=fps, frames=start, review="静音顺看一次，核对动作起点、接触、结果和人物反应。")


# Shot cards are designed for blocking review. Coordinates are in a virtual 768 x 432 stage.
_W, _H = 768, 432
_INK, _DIM, _GOLD, _TEAL = "#f3f0e8", "#a3b6c5", "#ffbe72", "#6ed9ca"


@lru_cache(maxsize=8)
def _font(size):
    for p in (Path.home()/"Library/Fonts/NotoSansCJKsc-Regular.otf",
              Path("/System/Library/Fonts/Hiragino Sans GB.ttc"),
              Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
              Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
              Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")):
        if p.is_file():
            return ImageFont.truetype(str(p), size, layout_engine=ImageFont.Layout.BASIC)
    return ImageFont.load_default()


def _label(d, x, y, width, text, *, size=16, lines=1, color=_INK):
    font = _font(size)
    words = " ".join(str(text).split())[:400]
    for i in range(lines):
        left, right = 0, len(words)
        while left < right:
            mid = (left+right+1)//2
            if d.textlength(words[:mid], font) <= width - 20:
                left = mid
            else:
                right = mid-1
        more = left < len(words)
        d.text((x, y+i*(size+4)), words[:left]+("…" if more and i==lines-1 else ""), color, font)
        words = words[left:].lstrip()
        if not words:
            break


def _card(s, shot, board, index):
    card = Image.new("RGB", (_W, _H), "#121e2c")
    d = ImageDraw.Draw(card)
    _label(d, 24, 12, 480, f"动态分镜    /    {board.get('title') or 'VAgent'}", size=17)
    _label(d, 530, 13, 230, f"{index:02} / {len(board['shots']):02}   ·   {shot['id']}   {shot['duration']:.2f} s",
           color=_TEAL, size=15)
    d.rounded_rectangle((19, 50, 504, 315), radius=12, fill="#1b3140")
    for x in (181, 342):
        d.line((x, 51, x, 314), fill="#284352")
    for y in (138, 226):
        d.line((20, y, 503, y), fill="#284352")
    d.line((20, 261, 503, 261), fill="#507385", width=2)
    _label(d, 34, 62, 452, f"走位示意    {s.get('character') or ''}  {s.get('scene') or ''}", color=_DIM, size=14)
    _label(d, 526, 54, 228, f"{shot['beat']}  /  {s.get('camera') or 'wide'}", color=_GOLD, size=18)
    _label(d, 526, 98, 230, f"{shot['mood']}  ·  看向{shot['gaze']}", lines=2, size=16)
    _label(d, 526, 146, 230, shot["performance"], color=_DIM, lines=3)
    _label(d, 526, 223, 230, shot.get("result") or shot.get("bridge") or shot["action"], lines=3)
    _label(d, 24, 332, 740, s.get("text") or shot["action"], size=20, lines=3)
    return card


def _pose(card, shot, s, t, progress):
    """Animated schematic. Face, gaze, body, hand reach, feet and trajectory have independent tracks."""
    img = card.copy()
    d = ImageDraw.Draw(img)
    side, cue = shot["side"], shot["cue"]
    z = float(s.get("zoom", 1))
    # Move the virtual camera relative to the subject. Never resample the image.
    centre = 260 - float(s.get("pan_x", 0)) * 45*(z - 1)
    ground = 261 - float(s.get("pan_y", 0)) * 12*(z - 1)
    travel = cue in ("travel", "jump", "impact", "climb")
    reach = min(1., max(0., (t-.15)/.7))
    u = reach*reach*(3-2*reach)
    x = centre + side*((u-.5)*154 if travel else -35 + 12*u)
    height = ((54 if cue == "jump" else 31) * math.sin(math.pi*reach) if cue in ("jump", "impact")
              else abs(math.sin(t*math.pi*6))*6 if travel else 0)
    if cue == "climb":
        for step in range(5):
            x0 = centre + side*((step/4-.5)*154)
            y0 = ground-step*14
            d.line((x0-16, y0, x0+16, y0), fill="#7595a4", width=3)
        height = 56*u + 6*abs(math.sin(math.pi*4*u))
    y = ground-height
    size = 1+.42*(z-1)
    turn = side*(1 if t > .2 else .2 + 4*t)
    startled = cue == "question" or bool(re.search("惊|怒|吓|shock|surpris|angry|worried", shot["mood"], re.I))
    lift = (6 if startled else 2)*math.sin(math.pi*u)
    if cue in ("impact", "jump"):
        lift -= 9*math.sin(math.pi*min(t/.15, 1))
    elif cue == "inspect":
        lift -= 21*min(1., u*2)
    head = y-72*size-lift
    target_x = centre + 151*side
    target_y = ground - {"jump":94, "climb":107, "inspect":10}.get(cue, 67)
    d.ellipse((x-23, ground-4, x+23, ground+4), fill="#0f2434")
    d.ellipse((target_x-6, target_y-6, target_x+6, target_y+6), outline=_GOLD, width=2)
    d.line((x, head, target_x, target_y), fill="#b49b77", width=1)
    hip = y-29*size
    stride = 12*math.sin(6*math.pi*t) if travel else 0.
    for k in (-1, 1):
        foot = x+k*(10*size+stride)
        d.line((x, hip, foot, y), fill=_TEAL, width=6)
    d.line((x, hip, x, head+12), fill=_TEAL, width=12)
    arm = 55*u if cue in ("contact", "explain") else -stride
    d.line((x, head+29, x+side*(17+arm), hip-2-arm*.48), fill=_GOLD, width=6)
    d.line((x, head+29, x-side*(14+stride), hip-3), fill=_TEAL, width=5)
    r = 16*size
    d.ellipse((x-r, head-r, x+r, head+r), fill=_TEAL)
    for k in (-1, 1):
        eye = x+turn*5 + k*r*.33
        d.ellipse((eye-2, head-3, eye+2, head+1), fill="#122331")
        d.line((eye-3, head-7-lift*.3, eye+3, head-7-lift*.3-k), fill="#122331", width=2)
    if startled:
        d.ellipse((x+turn*4-3, head+4, x+turn*4+3, head+9), fill="#122331")
    elif re.search("乐|笑|开心|happy|joy", shot["mood"], re.I):
        d.arc((x-4, head+1, x+8, head+9), 5, 175, fill="#122331", width=2)
    d.rectangle((20, 306, 20+483*progress, 309), fill=_GOLD)
    return img


def _valid(path, frames):
    if path.is_symlink() or not path.is_file():
        return False
    result = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov",
                             "-select_streams", "v:0", "-show_entries", "stream=nb_frames",
                             "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=15)
    return result.returncode == 0 and result.stdout.strip() == str(frames)


def _file_digest(movie):
    with movie.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def animatic(board: dict, cache: Path) -> dict:
    """Render a silent annotated animatic with frame-accurate holds and edits."""
    plan = propose(board)
    if plan["duration"] > 1800 or plan["frames"] > 60000:
        raise ValueError("请分段预演，每段最多 30 分钟或 6 万帧")
    cache = Path(cache).absolute()
    if cache.is_symlink():
        raise ValueError("预演缓存路径不能是符号链接")
    cache.mkdir(parents=True, exist_ok=True)
    # Encode a new draft whenever the renderer or the direction changes.
    version = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    digest = hashlib.sha256(json.dumps([version, board], sort_keys=True, allow_nan=False).encode()).hexdigest()
    out = cache/f"animatic-{digest}.mp4"
    n = plan["frames"]
    info = dict(path=str(out), duration=plan["duration"], frames=n, fps=plan["fps"], kind="animatic", silent=True)
    stamp = out.with_suffix(".sha256")
    if (not stamp.is_symlink() and stamp.is_file() and stamp.stat().st_size == 64
            and not out.is_symlink() and out.is_file() and stamp.read_bytes() == _file_digest(out).encode()):
        return dict(info, cached=True, rendered=0, reused=len(plan["shots"]))

    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        target = Path(tmp)/"draft.mp4"
        cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s:v", f"{_W}x{_H}", "-r", str(plan["fps"]), "-i", "pipe:0", "-an", "-c:v", "libx264",
               "-threads", "2", "-preset", "ultrafast", "-crf", "21", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(target)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            for i, (s, shot) in enumerate(zip(board["shots"], plan["shots"]), 1):
                card = _card(s, shot, board, i)
                active = s["frames"] - s.get("hold", 0)
                for f in range(s["frames"]):
                    t = min(1., f / max(1, active-1))
                    img = _pose(card, shot, s, t, (f+1)/s["frames"])
                    encoder.stdin.write(img.tobytes())
        if encoder.returncode or not _valid(target, n):
            raise ValueError("动态分镜帧数或编码异常")
        receipt = target.with_suffix(".sha256")
        receipt.write_bytes(_file_digest(target).encode())
        os.replace(target, out)
        os.replace(receipt, stamp)
    return dict(info, cached=False, rendered=len(plan["shots"]), reused=0)
