"""Typed, editable direction. All creative decisions are stored before synthesis."""

from __future__ import annotations

import re
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

Language = Literal["en", "zh"]
Animal = Literal["fox", "rabbit", "bear"]
Role = Literal["narrator", "animal", "robot"]
World = Literal["forest", "meadow", "sunset", "moonlight"]
Action = Literal[
    "talk",
    "walk",
    "listen",
    "call",
    "discover",
    "broken",
    "wave",
    "repair",
    "roll",
    "spin",
    "jump",
    "climb",
    "point",
    "watch",
    "nod",
    "run",
]
Camera = Literal["wide", "two", "animal", "robot", "insert", "follow", "reverse"]
Mood = Literal["calm", "happy", "worried", "curious"]
ASSETS = {
    key: list(get_args(kind))
    for key, kind in {
        "animal": Animal,
        "speaker": Role,
        "world": World,
        "action": Action,
        "camera": Camera,
        "mood": Mood,
        "lang": Language,
    }.items()
}


class Spec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Voice(Spec):
    voice: str = Field(min_length=1)
    speed: float = Field(gt=0.4, le=1.8)
    pitch: float = Field(ge=0.75, le=1.35)


class Shot(Spec):
    text: str = Field(min_length=1, max_length=500)
    speaker: Role
    world: World
    action: Action
    camera: Camera
    mood: Mood = "calm"
    performer: Literal["animal", "robot"] = "animal"
    subject: Literal["animal", "robot", "both"] = "both"
    pause: float = Field(default=0.38, ge=0, le=8)

    @model_validator(mode="after")
    def check_cast(self):
        if self.subject != "both":
            if self.speaker not in ("narrator", self.subject):
                raise ValueError("The speaking actor must be present in this shot")
            if self.camera in ("animal", "robot") and self.camera != self.subject:
                raise ValueError("This close-up needs the corresponding actor")
        if self.action == "repair" and self.subject != "both":
            raise ValueError("Wheel repair needs both characters")
        return self


class Board(Spec):
    format: Literal["vagent.animation/1"] = "vagent.animation/1"
    title: str = Field(min_length=1, max_length=120)
    lang: Language
    animal: Animal
    voices: dict[Role, Voice]
    shots: list[Shot] = Field(min_length=1)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_voices(self):
        if set(self.voices) != set(get_args(Role)):
            raise ValueError("Expected voices for narrator, animal and robot")
        return self


def cast(lang):
    presets = (("af_heart", 0.85, 1), ("am_liam", 0.80, 1.14), ("af_sky", 0.83, 1.06))
    if lang == "zh":
        presets = (("zf_008", 0.96, 1), ("zf_001", 1, 1.07), ("zm_010", 0.98, 1.12))
    return {role: Voice(voice=v, speed=s, pitch=p) for role, (v, s, p) in zip(get_args(Role), presets)}


ROBOT = r"\brobot\b|机器人|\bbot\b|比比"
ANIMAL = r"\b(?:fox|rabbit|bunny|bear|animal)\b|狐狸|小兔|兔子|小熊|小动物"
PREFIX = re.compile(r"^([^:：\n]{1,24})[:：]\s*(.+)$")
QUOTE = re.compile(r'(“[^”]+”|"[^"]+"|「[^」]+」)')
HAN = re.compile(r"[\u4e00-\u9fff]")


def _chunks(text, lang):
    # Split at sentence boundaries, and cap TTS inputs even without punctuation.
    if len(text) <= 180 and text.startswith(("“", "「", '"')):
        yield text.strip()
        return
    for line in re.split(r"(?<=[.!?])\s+|(?<=[。？！])(?=[^”」])", text.strip()):
        line = line.strip()
        if not re.search(r"\w", line):
            continue
        while line:
            if lang == "zh":
                cut = min(56, len(line))
                if cut < len(line):
                    cut = max(line.rfind("，", 20, cut) + 1, 0) or cut
            else:
                words = list(re.finditer(r"\S+", line))
                cut = words[29].end() if len(words) > 30 else len(line)
            yield line[:cut].strip()
            line = line[cut:].strip()


def _parse(paragraphs, lang, notes):
    aliases = {"oliver": "animal", "奥利弗": "animal"}
    for p in paragraphs:
        for match in re.finditer(r"(fox|rabbit|bunny|bear|robot) (?:named|called) (\w+)", p, re.I):
            aliases[match[2].lower()] = "robot" if match[1].lower() == "robot" else "animal"
        for match in re.finditer(
            r"(小兔子?|小狐狸|小熊|机器人)(?:名叫|叫做|叫)?([\u4e00-\u9fff]{2})(?=[，。：“说问喊])", p
        ):
            aliases[match[2]] = "robot" if "机器" in match[1] else "animal"

    def role(s):
        if re.search(ROBOT, s, re.I):
            return "robot"
        if re.search(ANIMAL, s, re.I):
            return "animal"
        return next((v for k, v in aliases.items() if k in s.lower()), None)

    last = None
    for par in paragraphs:
        prefix = PREFIX.match(par)
        if prefix:
            label, content = prefix.groups()
            who = "narrator" if label.lower() in ("narrator", "旁白") else role(label)
            if who and re.search(r"\b(?:said|asked|replied)\b|说|问|回答", label, re.I):
                # A prose attribution belongs to the narrator, unlike a role prefix.
                yield "narrator", label + par[len(label)]
            if who:
                for line in _chunks(content, lang):
                    yield who, line
                last = who
                continue
            if len(label.split()) == 1 and not re.search(r"[，。！？“”]", label):
                notes.append(f"Unmapped speaker {label!r}. Kept the full line as narration.")
        parts = QUOTE.split(par)
        for i, part in enumerate(parts):
            if not part.strip():
                continue
            if i % 2 == 0:
                for line in _chunks(part, lang):
                    if re.search(r"\w", line):
                        yield "narrator", line
                continue
            attribution = (
                r"\b(said|asked|cried|answered|called|shouted|replied|whispered)\b|说|问|答|喊|叫道"
            )
            who = None
            for tag in (parts[i + 1], parts[i - 1]):
                if re.search(attribution, tag, re.I):
                    who = role(tag)
                    if who:
                        break
            if not who and re.search(r"\bbeep\b|哔|嘀", part, re.I):
                who = "robot"
            if not who:
                who = "robot" if last == "animal" else "animal"
                notes.append(f"Check inferred {who} voice for {part[:30]}")
            last = who
            for line in _chunks(part, lang):
                yield who, line


# Ordered so that concrete prop interactions beat broad words such as "found".
RULES = [
    ("repair", r"\b(?:fix|repair|mend)\w*\b|修好|修理|修复|装上"),
    ("broken", r"broken|lost a wheel|轮子.*坏|坏.*轮|轮子掉"),
    ("point", r"蝴蝶在跳舞|butterfly dances"),
    ("jump", r"\b(?:jump|hop|leap)\w*\b|跳|蹦"),
    ("spin", r"turn(?:ed)? around|spun|spin\b|转圈|转身|转了?一圈"),
    ("roll", r"\broll\w*|rolled|滚动|向前滑"),
    ("point", r"\bpoint\w*|metal arms|指向|指着|张开.*手"),
    ("watch", r"sunset|watched|stargaz|日落|夕阳|仰望|看星"),
    ("climb", r"\bclimb\w*|top of a hill|爬上|山顶"),
    ("nod", r"\bnod\w*|点头"),
    ("listen", r"heard|listen|strange sound|听见|听到|侧耳"),
    ("wave", r"wav(?:e|ed|ing)\b|挥手|招手"),
    ("discover", r"found|discovered|发现|找到"),
    ("run", r"\b(?:ran|run|running|explored|adventures)\b|奔跑|探险|探索|跑去"),
    ("walk", r"\b(?:walk|stroll)\w*|散步|走过|走在|走进"),
]


def plan_story(source: str, *, title=None, lang=None, animal=None, default_world="forest"):
    rows = source.strip().lstrip("\ufeff").splitlines()
    if not rows:
        raise ValueError("Empty story")
    heading = rows[0].strip()
    has_title = heading.startswith("#") or (
        len(rows) > 1
        and not rows[1].strip()
        and len(heading) < 85
        and not PREFIX.match(heading)
        and not re.search(r'[。！？.!?”"]$', heading)
    )
    if has_title:
        rows.pop(0)
        title = title or heading.lstrip("# ").strip()
    paragraphs = [p.strip() for p in rows if p.strip()]
    body = " ".join(paragraphs)
    lang = lang or ("zh" if HAN.search(body) else "en")
    animal = animal or (
        "rabbit"
        if re.search("rabbit|bunny|兔", source, re.I)
        else "bear" if re.search(r"\bbear\b|小熊", source, re.I) else "fox"
    )
    title = title or ("林间奇遇" if lang == "zh" else "A Forest Adventure")
    notes, shots = [], []
    wheel_story = bool(re.search(r"\bwheel[s]?\b|轮子|车轮|木轮", body, re.I))
    world = default_world
    turns = list(_parse(paragraphs, lang, notes))
    if not turns:
        raise ValueError("Story has no spoken lines")
    has_animal = any(w == "animal" or re.search(ANIMAL, s, re.I) for w, s in turns)
    has_bot = any(w == "robot" or re.search(ROBOT, s, re.I) for w, s in turns)
    if not has_animal and not has_bot:
        notes.append("Default cast used. Check character assignments in the storyboard.")
    seen_robot = not has_animal
    actor = "animal" if has_animal else "robot"
    for who, line in turns:
        if re.search(r"moonlight|moonlit|at night|星空|夜晚|月光|夜幕", line, re.I):
            world = "moonlight"
        elif re.search(r"sunset|dusk|sun went down|top of a hill|夕阳|日落|山顶|黄昏", line, re.I):
            world = "sunset"
        elif re.search(r"meadow|草地|花田", line, re.I):
            world = "meadow"
        elif re.search(r"forest|morning|树林|森林|清晨", line, re.I):
            world = "forest"
        if who == "robot" or re.search(ROBOT, line, re.I):
            seen_robot = True
        action = next((k for k, pattern in RULES if re.search(pattern, line, re.I)), "talk")
        if action in ("broken", "repair") and not wheel_story:
            action = "talk"
        if who == "robot" and re.search("beep|help|哔|救命|帮", line, re.I):
            action = "call"
        if action in ("broken", "repair"):
            seen_robot = True
        subject = "both" if seen_robot else "animal"
        if not has_animal and has_bot and action != "repair":
            subject = "robot"
        if who != "narrator":
            actor = who
        elif re.search(ANIMAL, line, re.I) and not re.search(ROBOT, line, re.I):
            actor = "animal"
        elif re.search(ROBOT, line, re.I):
            actor = "robot"
        if action == "repair":
            actor = "animal"
        if subject != "both":
            actor = subject
        mood = (
            "worried"
            if action in ("broken", "call")
            else (
                "happy"
                if re.search("joy|smil|thank|happy|friends|笑|谢|开心|朋友|高兴", line, re.I)
                else "curious" if action == "listen" or re.search("[?？]", line) else "calm"
            )
        )
        camera = (
            "follow"
            if action in ("walk", "run", "climb")
            else (
                "reverse"
                if action == "watch"
                else (
                    "insert"
                    if action == "broken"
                    else (
                        "wide"
                        if action in ("jump", "spin", "roll", "point")
                        else (
                            "two"
                            if action == "repair"
                            else (
                                who
                                if who != "narrator"
                                else (
                                    "animal"
                                    if action == "listen" and subject != "robot"
                                    else actor if action == "nod" else "two"
                                )
                            )
                        )
                    )
                )
            )
        )
        if shots and re.fullmatch(
            r"(?:said|asked|replied|cried) .{1,30}[.,!?]?|.{1,8}[说道问喊]+[，。：]?", line, re.I
        ):
            camera = shots[-1].camera
        shots.append(
            Shot(
                speaker=who,
                text=line,
                world=world,
                camera=camera,
                subject=subject,
                performer=actor,
                action=action,
                mood=mood,
                pause={"repair": 1.1, "jump": 0.85, "watch": 1.35}.get(action, 0.38),
            )
        )
    return Board(title=title, lang=lang, animal=animal, voices=cast(lang), shots=shots, notes=notes)
