"""Create a Robot episode revision by replacing or resynthesizing a sentence."""
from __future__ import annotations

import argparse
import json
from math import gcd, isfinite
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from scipy.signal import resample_poly
import soundfile as sf

from .. import cache as cachemod
from .. import config as configmod
from ..audio.narration import _align, _cache_digest, _effective_instruct, _pcm16_round_trip
from ..run_manifest import sha256_file
from ..script.parse import spoken_text
from ..tts import get_provider
from ..tts.base import SR, Speech, Unit


def _legacy_takes(rows: list[dict], audio: np.ndarray, config: dict, lang: str) -> list[dict]:
    """Recover a pre-manifest episode only when its recorded PCM matches the cache."""
    spec = config["tts"][lang]
    provider = get_provider(spec, config["paths"]["models"])
    cache = cachemod.Cache(config["paths"]["cache"], f"tts/{lang}")
    speed = float(spec.get("speed", 1.0))
    pcm = (audio * 32768).astype("<i2").tobytes()
    cursor = 0
    records = []
    # A newly locked voice uses its own cache namespace. Recover the boundaries of
    # pre-manifest recordings from old takes, but only when their PCM matches.
    historical = {}
    if getattr(provider, "reference_profile", None):
        for file in cache.dir.glob("*.json"):
            meta = cache.get_json(file.stem)
            if meta and meta.get("voice") == spec["voice"] and meta.get("speed") == speed:
                historical.setdefault(meta.get("text"), []).append(file.stem)
    for row in rows:
        text = spoken_text(row["text"], lang)
        instruct, _ = _effective_instruct(provider, text, lang, spec["voice"], spec.get("instruct", ""))
        digests = [_cache_digest(provider, text, lang, spec["voice"], speed, instruct, legacy=legacy)
                   for legacy in (False, True)]
        for digest in dict.fromkeys([*digests, *historical.get(text, [])]):
            meta = cache.get_json(digest)
            wav = cache.path(digest, ".wav")
            if not meta or not wav.is_file():
                continue
            samples, rate = sf.read(wav, dtype="int16")
            if rate != SR or samples.ndim != 1 or len(samples) == 0:
                continue
            start = pcm.find(samples.astype("<i2", copy=False).tobytes(), cursor * 2)
            if start < 0 or start % 2 or any(pcm[cursor * 2:start]):
                continue
            first = start // 2
            cursor = first + len(samples)
            records.append({**row, **meta, "start_sample": first, "end_sample": cursor})
            break
        else:
            raise ValueError(f"无法从现有缓存核对旧版制作目录的第 {row['id']} 句")
    if any(pcm[cursor * 2:]):
        raise ValueError("录好的音轨里有无法核对的尾段")
    return records


def _takes(folder: Path, board: dict, lang: str, config: dict) -> tuple[dict, list[dict], dict[int, Speech]]:
    from story.narrate import narration_layout, narration_spans, sentence_shots

    suffix = "" if lang == "zh" else "_en"
    voice_file = folder / "build" / f"voice{suffix}.wav"
    timeline = json.loads((folder / f"timeline{suffix}.json").read_text(encoding="utf-8"))
    from story.personal_voice import compatible_take, configure

    configure(config, folder, board, lang, "config")
    spec = config["tts"][lang]
    connected = spec.get("provider") == "doubao"
    if ((connected or spec.get("provider") == "personal_clone" or spec.get("real_pip")) and
            any(timeline.get("tts_engine", {}).get(k) != spec[k] for k in ("provider", "model", "voice"))):
        raise ValueError("原音轨与默认讲解音色不同，请先用 --tts final 重新合成该语言，避免混用音色")
    if timeline.get("voice_sha256") and timeline["voice_sha256"] != sha256_file(voice_file):
        raise ValueError("时间线与配音文件不匹配")
    audio, rate = sf.read(voice_file, dtype="float32")
    if rate != SR or audio.ndim != 1:
        raise ValueError("原配音需要是 story.render 生成的 24 kHz 单声道 WAV")

    shots = board["shots"]
    full, bounds = narration_layout(shots, lang)
    rows = [
        {"id": i, "text": full[start:end].strip(), "shot_ids": sentence_shots(full, bounds, shots, start, end)}
        for i, (start, end, _) in enumerate(narration_spans(full, bounds, shots, lang, connected=connected), 1)
    ]
    records = timeline.get("sentences")
    if records is None:
        records = _legacy_takes(rows, audio, config, lang)
    if len(records) != len(rows):
        raise ValueError("分镜台词已改动，现有音轨无法按句复用")
    reuse = {}
    cursor = 0
    for row, record in zip(rows, records):
        if not compatible_take(spec, record.get("engine", "")):
            raise ValueError(f"第 {row['id']} 句与指定英文声线不同，请先用 --tts final 重配英文，避免混用音色")
        if any(record.get(key) != value for key, value in row.items()):
            raise ValueError(f"第 {row['id']} 句的台词或镜头归属已改动")
        start, end = record["start_sample"], record["end_sample"]
        if not isinstance(start, int) or not isinstance(end, int) or not (cursor <= start < end <= len(audio)):
            raise ValueError(f"第 {row['id']} 句的音频边界无效")
        cursor = end
        reuse[row["id"]] = Speech(
            audio[start:end], [Unit(**u) for u in record["units"]],
            record["exact"], record["engine"], list(record["notes"]),
        )
    return timeline, records, reuse


def _selected(timeline: dict, records: list[dict], shot: int | list[int] | None, at: float | None) -> list[dict]:
    if at is not None:
        if not isfinite(at) or not (0 <= at < timeline["duration"]):
            raise ValueError("秒数必须在成片时间内")
        sample = round(at * SR)
        for record in records:
            if record["start_sample"] <= sample < record["end_sample"]:
                return [record]
        shot = next((s["id"] for s in timeline["shots"] if s["start"] <= at < s["end"]), None)
    ids = set(shot if isinstance(shot, list) else [shot])
    known = {sid for record in records for sid in record["shot_ids"]}
    if ids - known:
        raise ValueError(f"找不到镜头 {ids - known}")
    result = [record for record in records if ids.intersection(record["shot_ids"])]
    if not result:
        raise ValueError("指定位置没有可返修的口播")
    return result


def _replacement(path: Path, text: str, lang: str) -> Speech:
    audio, rate = sf.read(path, dtype="float32", always_2d=True)
    mono = audio.mean(axis=1)
    if not len(mono) or not np.isfinite(mono).all() or not np.any(mono):
        raise ValueError("替换音频为空或无有效样本")
    if rate != SR:
        common = gcd(rate, SR)
        mono = resample_poly(mono, SR // common, rate // common)
    speech = Speech(_pcm16_round_trip(mono), [], False, "replacement", ["从本地录音替换整句"])
    _align(speech, spoken_text(text, lang), lang)
    return speech


def repair(folder: Path, lang: str, *, shot: int | list[int] | None, at: float | None,
           replacement: Path | None = None, output: Path | None = None) -> Path:
    """Build a separate, complete revision without modifying the source episode."""
    from story import narrate, render

    folder, board = render.load(folder.resolve())
    if not narrate.has_lang(board, lang) or not (folder / "robot2/beats.py").is_file():
        raise ValueError(f"需要 {lang} 的 Robot 制作目录和对应的完整台词")
    if board.get("script"):
        script = Path(board["script"]).expanduser()
        if not script.is_absolute():
            script = configmod.PROJECT / script
        narrate.check_script(board, script.read_text(encoding="utf-8"))

    config = configmod.load()
    timeline, records, reuse = _takes(folder, board, lang, config)
    selected = _selected(timeline, records, shot, at)
    for row in selected:
        del reuse[row["id"]]
    if replacement is not None:
        if len(selected) != 1:
            raise ValueError("一个 WAV 对应一句口播。可用 --at 指定该句实际开口的秒数")
        row = selected[0]
        reuse[row["id"]] = _replacement(replacement, row["text"], lang)

    destination = (output or folder.with_name(f"{folder.name}_repair_{lang}")).resolve()
    if destination.is_relative_to(folder) or destination.exists():
        raise ValueError(f"请使用源制作目录以外的新输出路径：{destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    print(f"返修 {lang} 第 {', '.join(str(row['id']) for row in selected)} 句", flush=True)

    def skip_generated(current, entries):
        top = Path(current).relative_to(folder)
        if top == Path("robot2"):
            return set(entries) & {"review", "manim"}
        if top == Path("build"):
            return set(entries) & {"robot2_zh", "robot2_en"}
        return []

    with tempfile.TemporaryDirectory(prefix=".vagent-repair-", dir=destination.parent) as staging:
        work = Path(staging) / destination.name
        shutil.copytree(folder, work, ignore=skip_generated)
        # Repair changes the timing of a single language. Both other-language
        # inputs and episode assets remain usable in the resulting revision.
        args = argparse.Namespace(only=None, portrait=False, draft=False, stills=True)
        render.render_language(work, board, lang, args, reuse=reuse)
        env = {
            **os.environ,
            "VAGENT_SKIP_ANTIGRAVITY": "1",
            "VAGENT_ENABLE_LLM_REPAIR": "0",
            "PYTHONPATH": os.pathsep.join([str(configmod.PROJECT / "src"), str(configmod.PROJECT),
                                          os.environ.get("PYTHONPATH", "")]),
        }
        subprocess.run([sys.executable, "-m", "robotfilm.robot_story", str(work), "--lang", lang],
                       cwd=configmod.PROJECT, env=env, check=True)
        if destination.exists():
            raise FileExistsError(destination)
        encoded_work = json.dumps(str(work), ensure_ascii=False)[1:-1]
        encoded_destination = json.dumps(str(destination), ensure_ascii=False)[1:-1]
        reports = (work / "run_manifest.json", work / "robot2" / "review" / f"renderer_trace_{lang}.json",
                   work / "robot2" / "review" / f"sky_recovery_{lang}.json")
        for report in reports:
            if report.is_file():
                text = report.read_text(encoding="utf-8")
                report.write_text(text.replace(encoded_work, encoded_destination), encoding="utf-8")
        work.rename(destination)
    return destination
