"""Animal adventures. Shared cast, connected performances and editable shot timing."""

from __future__ import annotations

from hashlib import sha256
import json
import math
from typing import Literal, get_args

from pydantic import Field
from .board import Spec

World = Literal["sunset", "overcast", "storm", "flood", "after", "memory", "dusk"]
Action = Literal[
    "drink",
    "watch",
    "chase",
    "listen",
    "surge",
    "warn",
    "run",
    "fall",
    "climb",
    "howl",
    "nuzzle",
    "wipe",
    "walk",
    "reveal",
]
Mood = Literal["joy", "alert", "fear", "warm", "sad", "brave"]
Camera = Literal[
    "portrait", "close", "profile", "track", "wide", "behind", "pair", "river", "ridge", "vista", "bush"
]
Speaker = Literal["narrator", "mother", "ash", "ink", "timber", "snow"]
CHOICES = {
    key: list(get_args(t))
    for key, t in dict(world=World, action=Action, mood=Mood, camera=Camera, speaker=Speaker).items()
}
CAST = {
    "narrator": (
        "zh_male_yuanboxiaoshu_uranus_bigtts",
        -9,
        "用自然的普通话讲述给孩子听的森林冒险故事，温暖有画面感，像在孩子身旁轻声讲故事。随情境自然变化，避免播音腔。",
    ),
    "mother": (
        "zh_female_vv_uranus_bigtts",
        -3,
        "像一位母亲隔着暴雨焦急地大声呼唤孩子，语气急切，声音清晰有力量。",
    ),
    "timber": (
        "zh_male_kailangdidi_uranus_bigtts",
        -6,
        "小河狸木牙，普通话男孩声，真挚质朴，吐字清晰，随心情自然变化。",
    ),
}


class WildShot(Spec):
    text: str = Field(min_length=1, max_length=120)
    speaker: Speaker = "narrator"
    take_end: bool = False
    world: World
    action: Action
    mood: Mood
    camera: Camera
    pause: float = Field(default=0.55, ge=0, le=8)


class WildBoard(Spec):
    format: Literal["vagent.wild/1"]
    lang: Literal["zh"] = "zh"
    title: str = Field(min_length=1, max_length=40)
    series: str = Field(min_length=1, max_length=30)
    season: int = Field(ge=1)
    arc: str = "寻找新家园"
    episode: int = Field(ge=1)
    hook: str
    theme: str
    question: str
    shots: list[WildShot] = Field(min_length=1)
    notes: list[str] = Field(default_factory=list)


def groups(shots):
    take = []
    for shot in shots:
        if take and (
            take[-1].speaker != shot.speaker
            or take[-1].take_end
            or sum(len(s.text) for s in take) + len(shot.text) > 95
        ):
            yield take
            take = []
        take.append(shot)
    if take:
        yield take


def take_audio(shots, folder):
    import soundfile as sf
    from vagent.tts import doubao
    from vagent.tts.base import SR, text_units

    text = "".join(s.text for s in shots)
    voice, rate, instruction = CAST[shots[0].speaker]
    key = sha256(json.dumps([doubao.MODEL, voice, rate, instruction, text]).encode()).hexdigest()[:20]
    path = folder / key
    path.mkdir(parents=True, exist_ok=True)
    wav, meta = path / "take.wav", path / "words.json"
    if not meta.exists() or not wav.exists():
        doubao._check_quota(text, instruction)
        (path / "text.txt").write_text(text, encoding="utf-8")
        result = doubao._cli(
            "tts",
            "--model",
            doubao.MODEL,
            "--speaker",
            voice,
            "--resource-id",
            doubao.MODEL,
            "--speech-rate",
            str(rate),
            "--instruction",
            instruction,
            "--text-file",
            str(path / "text.txt"),
            "--format",
            "wav",
            "--sample-rate",
            str(SR),
            "--subtitle",
            "--output",
            str(wav),
            "--timeout",
            "90s",
        )
        if result.get("status") != "success" or not wav.is_file():
            raise RuntimeError(f"Speech synthesis failed for {key}")
        meta.write_text(json.dumps(result["result"]["sentences"], ensure_ascii=False))
    samples, sr = sf.read(wav, dtype="float32")
    if sr != SR or samples.ndim != 1 or not samples.any():
        raise ValueError(f"Invalid audio {key}")
    units = doubao._timings(json.loads(meta.read_text()), text, "zh", len(samples) / SR)
    if not units or len(units) != len(text_units(text, "zh")):
        raise ValueError(f"Check word timestamps in {meta}")
    print(f"{key} {voice} {len(samples)/SR:.2f}s {text[:12]}", flush=True)
    return key, samples, units


def captions(text):
    import re

    phrases = re.findall(r"[^，。？！、]+[，。？！、]?", text)
    for phrase in phrases:
        if len(phrase) <= 16:
            yield phrase
            continue
        # Prefer a natural grammatical join near the middle over a one-word tail.
        splits = [
            m.start() for m in re.finditer("突然|已经|终于|竟然|正在|正静静|从山间|一遍又一遍", phrase)
        ]
        k = min(
            [n for n in splits if 5 <= n <= len(phrase) - 5] or [len(phrase) // 2],
            key=lambda i: abs(i - len(phrase) / 2),
        )
        yield from captions(phrase[:k])
        yield from captions(phrase[k:])


def prepare(board, folder, *, record_take=None, voices=None):
    import numpy as np
    import soundfile as sf
    from vagent.tts.base import SR, text_units

    build = folder / "build"
    build.mkdir(exist_ok=True)
    if (record_take is None) != (voices is None):
        raise ValueError("Specify both the episode take recorder and its speaker map")
    if record_take is None:
        record_take = take_audio
        voices = {role: settings[0] for role, settings in CAST.items()}
    missing = {s.speaker for s in board.shots}.difference(voices)
    if missing:
        raise ValueError(f"Provide episode voices for {sorted(missing)}")
    # Retain speech within each take. Only replace the quiet joins between shots.
    pieces, lines, subs = [], [], []
    cursor = round(2.55 * SR)
    pieces.append(np.zeros(cursor, np.float32))
    for group in groups(board.shots):
        key, samples, words = record_take(group, build / "takes")
        k = 0
        for shot in group:
            count = len(text_units(shot.text, "zh"))
            if not count:
                raise ValueError("Every shot needs spoken text")
            start = max(0, words[k].start - 0.065)
            if k:
                start = max(start, (words[k - 1].end + words[k].start) / 2)
            last = words[k + count - 1]
            stop = min(len(samples) / SR, last.end + 0.105)
            if k + count < len(words):
                stop = min(stop, (last.end + words[k + count].start) / 2)
            else:
                # A provider timestamp can end in the middle of a syllable. Preserve audible tails.
                audible = np.flatnonzero(np.abs(samples) > 0.009)
                acoustic_end = (audible[-1] + 1) / SR if len(audible) else last.end
                stop = min(len(samples) / SR, max(stop, acoustic_end + 0.095))
            a, b = round(start * SR), round(stop * SR)
            dry = samples[a:b].copy()
            edge = min(len(dry) // 3, int(0.005 * SR))
            dry[:edge] *= np.linspace(0, 1, edge)
            dry[-edge:] *= np.linspace(1, 0, edge)
            dry *= min(0.94 / max(0.001, abs(dry).max()), 0.112 / max(0.001, np.sqrt(np.mean(dry**2))))
            shift = (cursor - a) / SR
            t0 = cursor / SR
            pieces.extend([dry, np.zeros(round(shot.pause * SR), np.float32)])
            cursor += len(dry) + len(pieces[-1])
            lines.append(
                dict(
                    **shot.model_dump(),
                    take=key,
                    start=t0,
                    end=t0 + len(dry) / SR,
                    until=cursor / SR,
                    exact=True,
                    voice=voices[shot.speaker],
                )
            )
            for part in captions(shot.text):
                begin = words[k].start + shift
                k += len(text_units(part, "zh"))
                subs.append(
                    dict(
                        text=part,
                        start=max(t0, begin - 0.05),
                        end=min(cursor / SR, words[k - 1].end + shift + 0.22),
                        speaker=shot.speaker,
                    )
                )
            subs[-1]["end"] = max(subs[-1]["end"], lines[-1]["end"])
    for s, n in zip(subs, subs[1:]):
        s["end"] = min(s["end"], n["start"] - 0.03)
    frames = math.ceil((cursor / SR + 2.65) * 30)
    pieces.append(np.zeros(frames * (SR // 30) - cursor, np.float32))
    dry = np.concatenate(pieces)
    lines[-1]["until"] = frames / 30
    rms = np.sqrt(np.mean(dry.reshape(frames, -1) ** 2, axis=1))
    plan = dict(
        **board.model_dump(exclude={"shots"}),
        lines=lines,
        subs=subs,
        frames=frames,
        fps=30,
        duration=frames / 30,
        mouth=np.minimum(1, rms * 5).round(3).tolist(),
    )
    sf.write(build / "voice.wav", dry, SR)
    (build / "timeline.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    return plan


def pilot(board, folder, workers=3):
    """Short voiced selects from the actual scene, without re-timing action or narration."""
    import numpy as np
    import soundfile as sf
    from .wild_score import mix
    from .series import FORMAT, cinema_edit

    if cinema_edit(folder, board.model_dump(mode="json")).get("format") == FORMAT:
        raise ValueError("此工程已有独立横屏分镜，请勿用旧版 pilot 覆盖时间轴和混音。")
    from .render import _run, _node, STORYBOOK_RENDERER, STAGE

    build = folder / "build"
    plan = prepare(board, folder)
    mix(plan, build)
    samples, sr = sf.read(build / "mix.wav", dtype="float32")
    times, audio = [], []
    for s in plan["lines"]:
        if s["action"] not in ("surge", "warn", "run", "fall", "howl") or s["camera"] == "vista":
            continue
        if len(times) > 30 * 24:
            break
        mid = (s["start"] + s["until"]) / 2
        width = s["until"] - s["start"]
        f0 = math.ceil((mid - width / 2) * 30)
        f1 = math.floor((mid + width / 2) * 30)
        times.extend(i / 30 for i in range(f0, f1))
        part = samples[f0 * (sr // 30) : f1 * (sr // 30)].copy()
        cut = min(960, len(part) // 2)
        part[:cut] *= np.linspace(0, 1, cut)[:, None]
        part[-cut:] *= np.linspace(1, 0, cut)[:, None]
        audio.append(part)
    if not times:
        raise ValueError("Select a performance shot for the pilot")
    sf.write(build / "pilot.wav", np.vstack(audio), sr)
    (build / "pilot.json").write_text(json.dumps(dict(plan, qa=times, qaFps=30), ensure_ascii=False))
    _run(
        _node(),
        STORYBOOK_RENDERER,
        "--html",
        STAGE.parent / "wild/index.html",
        "--plan",
        build / "pilot.json",
        "--out",
        build / "pilot.mp4",
        "--fps",
        30,
        "--duration",
        len(times) / 30,
        "--width",
        540,
        "--height",
        960,
        "--workers",
        workers,
    )
    out = folder / "pilot_zh.mp4"
    _run(
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        build / "pilot.mp4",
        "-i",
        build / "pilot.wav",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-af",
        "loudnorm=I=-16:TP=-1.6:LRA=9",
        "-ar",
        48000,
        "-movflags",
        "+faststart",
        out,
    )
    return out


def start_episode(manifest, number, folder, *, legacy_portrait=False):
    """Instantiate a storyboard only where an artist has supplied shot direction."""
    import shutil

    season = json.loads(manifest.read_text(encoding="utf-8"))
    if (
        not isinstance(season, dict)
        or not {"episodes", "characters", "world", "season", "series", "arc"} <= season.keys()
    ):
        raise ValueError("Missing season, cast, world or episodes")
    episodes = season["episodes"]
    previous = None
    for i, item in enumerate(episodes, 1):
        if (
            not isinstance(item, dict)
            or not {"id", "party", "title", "theme", "question", "hook", "from", "to", "turn", "handoff"}
            <= item.keys()
        ):
            raise ValueError(f"Incomplete continuity record at episode {i}")
        if item["id"] != i or (previous and previous["to"] != item["from"]):
            raise ValueError(f"Check continuity at episode {i}")
        if not set(item["party"]).issubset(season["characters"]):
            raise ValueError(f"Unknown member of the party at episode {i}")
        previous = item
    if not 1 <= number <= len(episodes):
        raise ValueError("Episode number outside the season")
    item = episodes[number - 1]
    path = manifest.with_name(f"{number:02d}.json")
    if not path.is_file():
        raise ValueError(
            f"Episode {number} is still in development. Supply the shot board {path.name} first."
        )
    board = WildBoard.model_validate_json(path.read_text(encoding="utf-8"))
    if (
        board.episode != number
        or any(getattr(board, k) != season[k] for k in ("series", "season", "arc"))
        or any(getattr(board, k) != item[k] for k in ("title", "question", "theme", "hook"))
    ):
        raise ValueError("Season metadata differs from the shot board")
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError(f"Use a fresh project folder instead of {folder}")
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, folder / "animation.json")
    story = "\n\n".join(s.text if s.speaker == "narrator" else f"「{s.text}」" for s in board.shots)
    (folder / "script_zh.txt").write_text(story + "\n", encoding="utf-8")
    prev = episodes[number - 2] if number > 1 else None
    state = dict(world=season["world"], previous=prev, current=item, characters=season["characters"])
    from ..qa.motion_review import review as review_motion

    state["motion_brief"] = review_motion(folder, board.model_dump(mode="json"))
    if board.series == "荒野之心" and not legacy_portrait:
        from .series import PRODUCTION, create

        # Retain the dialogue board for the editor and TTS. Cut the action independently.
        state["production"] = PRODUCTION
        create(folder, "wildheart", number, title=board.title, adventure=True)
    (folder / "continuity.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return folder / "animation.json"


def inspect_type(video, plan):
    """A captured WebGL canvas can hide DOM text even with perfect timing metadata."""
    import subprocess
    import numpy as np

    frames = sorted({0, *(round(15 * (s["start"] + s["end"])) for s in plan["subs"])})
    select = "+".join(f"eq(n\\,{i})" for i in frames)
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(video),
        "-map",
        "0:V:0",
        "-vf",
        f"select={select},scale=540:960",
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "-",
    ]
    rgb = np.frombuffer(subprocess.check_output(cmd), np.uint8).reshape(-1, 960, 540, 3)
    if len(rgb) != len(frames):
        raise ValueError("Could not sample all caption frames")

    # Find the high-contrast white / warm text strokes within the known title and subtitle bands.
    def strokes(image):
        c = image.astype(np.int16)
        lit = (c[:, :, 0] > 211) & (c[:, :, 1] > 194) & (c[:, :, 2] > 97)
        return int((lit & (c[:, :, 1] - np.roll(c[:, :, 1], 2, axis=0) > 66)).sum())

    title = strokes(rgb[0, 62:230, 38:-38])
    counts = [strokes(frame[787:840, 22:-22]) for frame in rgb[1:]]
    if title < 180 or any(k < 20 for k in counts):
        raise ValueError(f"Check title and caption layers. Title {title}, captions {counts}")
    return dict(title_strokes=title, caption_samples=len(counts), min_caption_strokes=min(counts))


def inspect_cut(video, plan, build):
    """Check stage motion and dry-track alignment independently of the browser."""
    import subprocess
    import numpy as np
    import soundfile as sf
    from scipy.signal import correlate
    from vagent.tts.base import SR

    def decode(*args):
        return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(video), *args, "-"])

    marks = inspect_type(video, plan)
    subs = plan["subs"]
    if any(not 0 <= s["start"] < s["end"] <= plan["duration"] for s in subs) or any(
        a["end"] > b["start"] for a, b in zip(subs, subs[1:])
    ):
        raise ValueError("Overlapping or invalid caption times")
    if "".join(s["text"] for s in subs) != "".join(s["text"] for s in plan["lines"]):
        raise ValueError("Captions do not cover the spoken script")
    raw = decode("-map", "0:V:0", "-vf", "scale=99:176,format=gray", "-f", "rawvideo")
    frames = np.frombuffer(raw, np.uint8).reshape((-1, 176, 99))
    speech, sr = sf.read(build / "voice.wav", dtype="float32")
    track = np.frombuffer(decode("-vn", "-ar", str(SR), "-ac", "1", "-f", "f32le"), np.float32)
    if sr != SR or len(frames) != plan["frames"]:
        raise ValueError("Source rate or frame count mismatch")
    motion, lags = [], []
    for i, line in enumerate(plan["lines"]):
        a = 0 if not i else round(line["start"] * 30)
        b = round(line["until"] * 30)
        scene = frames[a:b, 42:138, 4:-4].astype(np.int16)
        changes = np.mean(np.abs(np.diff(scene, axis=0)), axis=(1, 2))
        edges = np.flatnonzero(np.r_[True, changes > 0.16, True])
        motion.append(
            dict(
                shot=i + 1,
                action=line["action"],
                max_still_frames=int(np.diff(edges).max()),
                median_change=round(float(np.median(changes)), 2) if len(changes) else 0,
            )
        )
        left, right = [round(line[k] * sr) for k in ("start", "end")]
        x, y = track[left:right], speech[left:right]
        match = correlate(x, y, method="fft") / max(1e-8, np.linalg.norm(x) * np.linalg.norm(y))
        lag = round(float(np.argmax(match) - len(y) + 1) * 1000 / sr, 3)
        if abs(lag) > 1000 / 30 or float(match.max()) < 0.18:
            raise ValueError(f"Check soundtrack timing in shot {i+1}")
        lags.append(lag)
    return dict(
        text_layers=marks,
        motion=motion,
        voice_lag_ms=lags,
        max_caption_chars=max(len(s["text"]) for s in subs),
    )
