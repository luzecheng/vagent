"""Native full-MP4 audio+video watch-fix-rewatch closed loop for vagent.

Feeds the complete rendered MP4 (both video frames and audio track) directly to
an audio+video multimodal model (local ``agy`` CLI, Gemini Files/GenerateContent,
OpenAI Responses ``video_read``, or offline reviewed JSON), collects timestamped
``timestamp + problem + fix`` flaws, applies targeted repairs + re-render when
enabled, and requires consecutive clean watch passes (default: 2) before passing.
"""
from __future__ import annotations

import base64
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable
import urllib.request

from .motion import digest
from .review_evidence import (
    SCHEMA_VERSION, RecordedReview, VideoReviewError, command, persist, report_paths,
    require_video_review, review_lock, shot_review_guidance, _load_review_json,
)

DEFAULT_TIMEOUT_S = 300
DEFAULT_MAX_ROUNDS = 3
DEFAULT_CLEAN_PASSES = 2
DEFAULT_MAX_FIXES_PER_ROUND = 3

SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1}
VALID_CATEGORIES = {
    "action_logic",
    "foot_contact",
    "reveal",
    "audio_sync",
    "motion_stutter",
    "caption_layout",
    "visual_glitch",
    "pacing",
    "framing",
    "audio_quality",
    "other",
}


def is_real_mp4(path: Path) -> bool:
    """Return True if path is a non-empty ISO BMFF MP4 (ignores tiny test stubs)."""
    try:
        if not path.is_file() or path.stat().st_size < 1024:
            return False
        with path.open("rb") as fh:
            header = fh.read(12)
        return len(header) >= 8 and header[4:8] == b"ftyp"
    except OSError:
        return False


def probe_video_info(movie: Path) -> dict[str, Any]:
    """Probe duration, resolution, fps, and audio stream presence via ffprobe."""
    info: dict[str, Any] = {
        "path": str(movie),
        "bytes": movie.stat().st_size if movie.is_file() else 0,
        "duration_s": 0.0,
        "width": 0,
        "height": 0,
        "has_audio": False,
    }
    if not shutil.which("ffprobe") or not movie.is_file():
        return info
    try:
        raw = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,width,height,nb_frames,avg_frame_rate,duration:stream_disposition=attached_pic:format=duration",
                "-of",
                "json",
                str(movie),
            ],
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        parsed = json.loads(raw.decode("utf-8", errors="replace"))
        dur = float((parsed.get("format") or {}).get("duration") or 0.0)
        info["duration_s"] = round(dur, 3)
        for stream in parsed.get("streams") or []:
            ctype = stream.get("codec_type")
            if ctype == "video" and not stream.get("disposition", {}).get("attached_pic") and not info["width"]:
                info["frames"] = stream.get("nb_frames")
                info["frame_rate"] = stream.get("avg_frame_rate")
                info["width"] = int(stream.get("width") or 0)
                info["height"] = int(stream.get("height") or 0)
            elif ctype == "audio" and not info["has_audio"]:
                info["has_audio"] = True
                info["audio_duration_s"] = float(stream.get("duration") or 0)
    except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
        pass
    return info


def prepare_review_proxy(movie: Path, work_dir: Path, *, max_bytes: int = 18_000_000) -> Path:
    """Return an upload-friendly MP4 retaining full audio track when the master is very large."""
    if not movie.is_file() or movie.stat().st_size <= max_bytes or not shutil.which("ffmpeg"):
        return movie
    proxy = work_dir / f"{movie.stem}_review_proxy.mp4"
    cmd = [
        "ffmpeg",
        "-y",
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(movie),
        "-map", "0:V:0",
        "-map", "0:a:0",
        "-vf",
        "scale='min(720,iw)':'min(720,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
        "-fps_mode", "passthrough",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "28",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        str(proxy),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    if res.returncode == 0 and proxy.is_file() and proxy.stat().st_size > 0:
        source, sample = probe_video_info(movie), probe_video_info(proxy)
        if (source.get("frames") and sample.get("frames") == source["frames"]
                and sample["frame_rate"] == source["frame_rate"]
                and sample["has_audio"] and source["has_audio"]
                and abs(sample["audio_duration_s"] - source["audio_duration_s"]) < 0.05
                and abs(sample["duration_s"] - source["duration_s"]) < 0.05):
            return proxy
    return movie


def parse_timestamp_seconds(value: Any) -> float | None:
    """Parse timestamps like '00:12.4', '1:05', '12.5s', or float seconds."""
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    text = str(value or "").strip()
    if not text:
        return None
    m = re.match(r"^(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$", text)
    if m:
        h = int(m.group(1) or 0)
        mins = int(m.group(2))
        secs = float(m.group(3))
        return round(h * 3600 + mins * 60 + secs, 2)
    m = re.match(r"^(\d+(?:\.\d+)?)s?$", text, re.I)
    if m:
        return round(float(m.group(1)), 2)
    return None


def format_timestamp(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "00:00.0"
    mins = int(seconds // 60)
    rem = seconds - mins * 60
    return f"{mins:02d}:{rem:04.1f}"


def validate_review_limits(max_rounds: int, clean_passes_required: int) -> None:
    if (type(max_rounds) is not int or type(clean_passes_required) is not int
            or not 2 <= clean_passes_required <= max_rounds):
        raise VideoReviewError("审片轮次必须为整数，且 2 ≤ clean_passes_required ≤ max_rounds")


_REVIEW_FIELDS = {"verdict", "audio_sync_ok", "motion_smooth_ok", "flaws", "issues", "findings"}


def _review_has_error(obj: dict[str, Any]) -> bool:
    """Check both the provider envelope and the review before accepting a verdict."""
    ok = obj.get("verdict") != "fix"
    valid_statuses = ("completed", "success", "passed" if ok else "needs_fix")
    return (
        obj.get("error") is not None
        or obj.get("is_error", False) is not False
        or obj.get("ok", ok) is not ok
        or ("status" in obj and obj["status"] not in valid_statuses)
    )


def _extract_json_obj(text: str) -> dict[str, Any] | None:
    """Accept a single JSON object, optionally fenced or in an agy result envelope."""
    def decode(value: str) -> dict[str, Any] | None:
        if not isinstance(value, str):
            return None
        value = value.strip()
        fenced = re.fullmatch(r"```(?:json)?(.*)```", value, flags=re.I | re.S)
        try:
            obj = _load_review_json(fenced.group(1) if fenced else value)
        except (ValueError, RecursionError):
            return None
        if not isinstance(obj, dict) or _review_has_error(obj):
            return None
        return obj

    obj = decode(text)
    if obj is not None and "result" in obj:
        if _REVIEW_FIELDS.intersection(obj) or "rounds" in obj:
            return None
        obj = decode(obj["result"])
    return obj


def _build_watch_prompt(
    movie: Path,
    *,
    lang: str,
    round_index: int,
    duration_s: float,
    previous_flaws: list[dict[str, Any]] | None = None,
    use_read_file_tool: bool = False,
) -> str:
    fps_hint = 1.0 if duration_s <= 0 or duration_s <= 540 else round(max(0.2, 500.0 / duration_s), 2)
    prev_block = ""
    if previous_flaws:
        lines = [
            f"- [{f['timestamp']}] ({f['severity']}/{f['category']}) {f['problem']} -> 改法: {f['fix']}"
            for f in previous_flaws[:6]
        ]
        prev_block = (
            "\n上一轮记录的问题（请重点复核这些问题是否已真正解决，同时检查是否引入新问题）：\n"
            + "\n".join(lines)
            + "\n"
        )
    read_instruction = ""
    if use_read_file_tool:
        read_instruction = (
            f"请先使用 read_file 工具直接打开视频文件 `{movie}`，并设置 VideoOptions："
            f'`ContentLayers: ["frames", "audio"]`, `FPS: {fps_hint}`, `MediaResolution: "medium"`'
            "（长片请分段看完）。该采样率只用于通看，关键动作另按原帧率分段复看。不要修改文件或执行命令。\n"
        )
    return f"""你是视频终剪审片导演（第 {round_index} 轮全片带声审看，语言：{lang}，时长约 {duration_s:.1f}s）。
{read_instruction}请把完整视频连同声音从头到尾看完一遍，像真实观众一样挑刺，重点检查：
1. 音画同步（口型、音效、转场、画面出现时机是否滞后或抢拍）；
2. 动态流畅度（有无掉帧、抽搐、穿模、长时间死帧/静止、跳剪）；
3. 字幕与排版（有无裁切、遮挡主体、重叠、错字、灰框残留、安全区越界）；
4. 声音质量（爆音、杂音、口播粘连、音量突变、不该出现的背景噪音）；
5. 画面与构图（黑屏、水印/残影、过曝/死黑、开头钩子无力）。
{shot_review_guidance(round_index)}
动作因果问题归入 action_logic，脚步支撑归入 foot_contact，意外提前揭晓归入 reveal。
即使播放流畅且音画同步，这些问题也要逐条写入 flaws，给出时间、证据和改法，判为 fix。
{prev_block}
只返回一个严格 JSON 对象（不要 Markdown 代码块外多余解释）：
{{
  "verdict": "pass | fix",
  "summary": "写出本轮重点复看的时间和实际观察到的变化",
  "audio_sync_ok": true,
  "motion_smooth_ok": true,
  "flaws": [
    {{
      "timestamp": "00:12.4",
      "severity": "critical | high | medium | low",
      "category": "{' | '.join(sorted(VALID_CATEGORIES))}",
      "problem": "具体在画面看到或声音听到的缺陷（带证据）",
      "fix": "具体可执行的改法",
      "repair_action": {{
        "kind": "beats_flag | subtitle_layout | trim_hook | rerender_manim | rerender_robot | audio_remix | manual",
        "target": "可选：beats.py / storyboard.json / manim_sky_{lang}.py / shot_id",
        "params": {{}}
      }}
    }}
  ]
}}

硬性约束：
- 只报告你在画面或音轨中真实观察到的问题，不得臆造。
- 如果全片音画同步、运动流畅、排版清晰且没有需要返修的问题，verdict 填 "pass" 且 flaws 返回 []。
- 按严重度从高到低列出问题；每个问题必须有精确时间戳（MM:SS.s）、问题描述和可执行改法。
"""


def normalize_watch_result(raw: dict[str, Any] | None, *, provider: str, elapsed_s: float) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise VideoReviewError(f"{provider} 未返回合法 JSON 审片结果")
    if _review_has_error(raw) or any(key in raw for key in ("issues", "findings", "rounds", "result")):
        raise VideoReviewError(f"{provider} 返回了错误或冲突的审片结果")
    if not isinstance(raw.get("summary", ""), str):
        raise VideoReviewError(f"{provider} 的 summary 必须是文本")
    verdict = raw.get("verdict")
    if verdict not in ("pass", "fix"):
        raise VideoReviewError(f"{provider} 必须明确返回 verdict 为 pass 或 fix")
    for key in ("audio_sync_ok", "motion_smooth_ok"):
        if not isinstance(raw.get(key), bool):
            raise VideoReviewError(f"{provider} 的 {key} 必须是布尔值")
    flaws_in = raw.get("flaws")
    if not isinstance(flaws_in, list):
        raise VideoReviewError(f"{provider} 返回的 flaws 不是数组")
    flaws: list[dict[str, Any]] = []
    for index, item in enumerate(flaws_in):
        field = f"{provider} flaws[{index}]"
        if not isinstance(item, dict):
            raise VideoReviewError(f"{field} 必须是对象")
        for key in ("problem", "fix"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise VideoReviewError(f"{field} 缺少有效的 {key}")
        timestamp = item.get("timestamp_s", item.get("timestamp"))
        if type(timestamp) not in (int, float, str) or (not isinstance(timestamp, str) and timestamp < 0):
            raise VideoReviewError(f"{field} 时间戳无效")
        try:
            ts_s = parse_timestamp_seconds(timestamp)
        except (ValueError, OverflowError) as exc:
            raise VideoReviewError(f"{field} 时间戳无效") from exc
        if ts_s is None or not math.isfinite(ts_s) or ts_s < 0:
            raise VideoReviewError(f"{field} 时间戳无效")
        sev = item.get("severity", "medium")
        cat = item.get("category", "other")
        if not isinstance(sev, str) or sev not in SEVERITY_ORDER:
            raise VideoReviewError(f"{field} severity 无效")
        if not isinstance(cat, str) or cat not in VALID_CATEGORIES:
            raise VideoReviewError(f"{field} category 无效")
        ra = item.get("repair_action")
        if not isinstance(ra, dict):
            ra = {"kind": "manual", "target": "", "params": {}}
        flaws.append(
            {
                "timestamp": format_timestamp(ts_s),
                "timestamp_s": ts_s,
                "severity": sev,
                "category": cat,
                "problem": item["problem"].strip(),
                "fix": item["fix"].strip(),
                "repair_action": {
                    "kind": str(ra.get("kind") or "manual"),
                    "target": str(ra.get("target") or ""),
                    "params": ra.get("params") if isinstance(ra.get("params"), dict) else {},
                },
            }
        )
    flaws.sort(key=lambda f: (-SEVERITY_ORDER.get(f["severity"], 0), f["timestamp_s"]))
    if flaws or not raw["audio_sync_ok"] or not raw["motion_smooth_ok"]:
        verdict = "fix"
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": provider,
        "elapsed_s": round(elapsed_s, 3),
        "verdict": verdict,
        "summary": str(raw.get("summary") or ("全片音画审片通过" if verdict == "pass" else f"发现 {len(flaws)} 处待修问题")),
        "audio_sync_ok": raw["audio_sync_ok"],
        "motion_smooth_ok": raw["motion_smooth_ok"],
        "flaws": flaws,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Native Audio+Video Review Adapters
# ─────────────────────────────────────────────────────────────────────────────

def _read_provider_json(data: bytes, provider: str) -> dict[str, Any]:
    try:
        body = _load_review_json(data.decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise VideoReviewError(f"{provider} 响应不是有效的 JSON") from exc
    if not isinstance(body, dict) or body.get("error") is not None:
        raise VideoReviewError(f"{provider} 响应格式错误或包含错误信息")
    return body


class VideoReviewAdapter:
    name = "base"

    def is_configured(self) -> bool:
        return False

    def watch(
        self,
        movie: Path,
        *,
        lang: str,
        round_index: int,
        duration_s: float,
        previous_flaws: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError


class AgyVideoReviewAdapter(VideoReviewAdapter):
    """Watch the full MP4 + audio natively via local Antigravity CLI (`agy`)."""

    name = "agy"

    def __init__(self, command: str | None = None, model: str | None = None, timeout: int = DEFAULT_TIMEOUT_S) -> None:
        self.command = command or os.environ.get("ANTIGRAVITY_CLI") or "agy"
        self.model = model or os.environ.get("VAGENT_VIDEO_REVIEW_MODEL") or os.environ.get("ANTIGRAVITY_MODEL")
        self.timeout = timeout

    def _argv(self) -> list[str]:
        parts = shlex.split(self.command)
        if not parts or not shutil.which(parts[0]):
            return []
        return parts

    def is_configured(self) -> bool:
        return bool(self._argv())

    def watch(
        self,
        movie: Path,
        *,
        lang: str,
        round_index: int,
        duration_s: float,
        previous_flaws: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        argv = self._argv()
        if not argv:
            raise VideoReviewError(f"找不到 Antigravity CLI: {self.command}")
        movie = movie.resolve()
        prompt = _build_watch_prompt(
            movie,
            lang=lang,
            round_index=round_index,
            duration_s=duration_s,
            previous_flaws=previous_flaws,
            use_read_file_tool=True,
        )
        cmd = [
            *argv,
            "--prompt",
            prompt,
            "--output-format",
            "json",
            "--mode",
            "plan",
            "--add-dir",
            str(movie.parent),
            "--print-timeout",
            f"{self.timeout}s",
        ]
        if self.model:
            cmd += ["--model", self.model]
        started = time.monotonic()
        try:
            done = subprocess.run(
                cmd,
                capture_output=True,
                stdin=subprocess.DEVNULL,
                text=True,
                timeout=self.timeout + 15,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise VideoReviewError(f"agy 视频审片超时 (>{self.timeout}s)") from exc
        except OSError as exc:
            raise VideoReviewError(f"无法启动 agy: {exc}") from exc
        elapsed = time.monotonic() - started
        if done.returncode != 0:
            detail = (done.stderr or done.stdout).strip()[-1000:]
            raise VideoReviewError(f"agy 返回非零退出码 {done.returncode}: {detail}")
        parsed = _extract_json_obj(done.stdout)
        return normalize_watch_result(parsed, provider=self.name, elapsed_s=elapsed)


class GeminiVideoReviewAdapter(VideoReviewAdapter):
    """Feed full MP4 + audio directly to Gemini (inline_data or Files API)."""

    name = "gemini"

    def __init__(self, api_key: str | None = None, model: str | None = None, timeout: int = DEFAULT_TIMEOUT_S) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        self.model = model or os.environ.get("VAGENT_VIDEO_REVIEW_MODEL") or "gemini-2.5-flash"
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _upload_file(self, video_path: Path) -> tuple[str, str]:
        """Upload MP4 via Gemini Files resumable API and wait until ACTIVE. Returns (name, uri)."""
        size = video_path.stat().st_size
        start_url = f"https://generativelanguage.googleapis.com/upload/v1beta/files?key={self.api_key}"
        meta = json.dumps({"file": {"display_name": video_path.name}}).encode("utf-8")
        req = urllib.request.Request(
            start_url,
            data=meta,
            headers={
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(size),
                "X-Goog-Upload-Header-Content-Type": "video/mp4",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            upload_url = resp.headers.get("X-Goog-Upload-URL") or resp.headers.get("x-goog-upload-url")
        if not upload_url:
            raise VideoReviewError("Gemini Files API 未返回上传 URL")
        put_req = urllib.request.Request(
            upload_url,
            data=video_path.read_bytes(),
            headers={
                "Content-Length": str(size),
                "X-Goog-Upload-Offset": "0",
                "X-Goog-Upload-Command": "upload, finalize",
                "Content-Type": "video/mp4",
            },
            method="POST",
        )
        with urllib.request.urlopen(put_req, timeout=self.timeout) as resp:
            data = _read_provider_json(resp.read(), self.name)
        file_obj = data.get("file", data)
        if not isinstance(file_obj, dict):
            raise VideoReviewError("Gemini Files API 上传响应格式错误")
        name, uri = file_obj.get("name"), file_obj.get("uri")
        if not isinstance(name, str) or not name.strip() or not isinstance(uri, str) or not uri.strip():
            raise VideoReviewError("Gemini Files API 上传响应缺少 name/uri")
        deadline = time.monotonic() + min(180, self.timeout)
        state = file_obj.get("state")
        while state == "PROCESSING" and time.monotonic() < deadline:
            time.sleep(2.0)
            poll = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/{name}?key={self.api_key}",
                method="GET",
            )
            with urllib.request.urlopen(poll, timeout=30) as resp:
                file_obj = _read_provider_json(resp.read(), self.name)
            state = str(file_obj.get("state") or "")
        if state != "ACTIVE":
            raise VideoReviewError(f"Gemini 文件处理未就绪: state={state}")
        return name, uri

    def _delete_file(self, name: str) -> None:
        try:
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/{name}?key={self.api_key}",
                method="DELETE",
            )
            urllib.request.urlopen(req, timeout=20).close()
        except Exception:
            pass

    def watch(
        self,
        movie: Path,
        *,
        lang: str,
        round_index: int,
        duration_s: float,
        previous_flaws: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if not self.is_configured():
            raise VideoReviewError("未配置 GEMINI_API_KEY / GOOGLE_API_KEY")
        prompt = _build_watch_prompt(
            movie,
            lang=lang,
            round_index=round_index,
            duration_s=duration_s,
            previous_flaws=previous_flaws,
            use_read_file_tool=False,
        )
        started = time.monotonic()
        uploaded_name: str | None = None
        with tempfile.TemporaryDirectory(prefix="vagent-vrev-") as tmp:
            video_for_api = prepare_review_proxy(movie, Path(tmp), max_bytes=18_000_000)
            try:
                if video_for_api.stat().st_size <= 18_000_000:
                    media_part: dict[str, Any] = {
                        "inline_data": {
                            "mime_type": "video/mp4",
                            "data": base64.b64encode(video_for_api.read_bytes()).decode("ascii"),
                        }
                    }
                else:
                    uploaded_name, uri = self._upload_file(video_for_api)
                    media_part = {"file_data": {"mime_type": "video/mp4", "file_uri": uri}}
                payload = {
                    "contents": [{"parts": [media_part, {"text": prompt}]}],
                    "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
                }
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    body = _read_provider_json(resp.read(), self.name)
                candidates = body.get("candidates")
                if not isinstance(candidates, list) or len(candidates) != 1:
                    raise VideoReviewError("Gemini 必须返回唯一一份审片结果")
                candidate = candidates[0]
                if not isinstance(candidate, dict) or candidate.get("finishReason") != "STOP":
                    raise VideoReviewError("Gemini 未完整生成审片结果")
                content = candidate.get("content")
                parts = content.get("parts") if isinstance(content, dict) else None
                if not isinstance(parts, list) or not parts or not all(
                    isinstance(part, dict) and isinstance(part.get("text"), str) for part in parts
                ):
                    raise VideoReviewError("Gemini 审片响应缺少有效文本")
                text = "".join(part["text"] for part in parts if not part.get("thought"))
                parsed = _extract_json_obj(text)
                return normalize_watch_result(parsed, provider=self.name, elapsed_s=time.monotonic() - started)
            except OSError as exc:
                raise VideoReviewError(f"Gemini 视频审片调用失败: {exc}") from exc
            finally:
                if uploaded_name:
                    self._delete_file(uploaded_name)


class OpenAIVideoReviewAdapter(VideoReviewAdapter):
    """Feed full MP4 + audio to OpenAI Responses API using server-side `video_read`."""

    name = "openai"

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int = DEFAULT_TIMEOUT_S,
    ) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or ""
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.environ.get("VAGENT_VIDEO_REVIEW_MODEL") or "gpt-6.3-astra"
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _upload_file(self, video_path: Path) -> str:
        boundary = f"----vagentBoundary{int(time.time() * 1000)}"
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"purpose\"\r\n\r\nuser_data\r\n".encode("utf-8"),
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{video_path.name}\"\r\n"
                f"Content-Type: video/mp4\r\n\r\n"
            ).encode("utf-8"),
            video_path.read_bytes(),
            f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
        body = b"".join(parts)
        req = urllib.request.Request(
            f"{self.base_url}/files",
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = _read_provider_json(resp.read(), self.name)
        file_id = data.get("id")
        if not isinstance(file_id, str) or not file_id.strip():
            raise VideoReviewError("OpenAI Files API 未返回 file id")
        return file_id

    def _delete_file(self, file_id: str) -> None:
        try:
            req = urllib.request.Request(
                f"{self.base_url}/files/{file_id}",
                headers={"Authorization": f"Bearer {self.api_key}"},
                method="DELETE",
            )
            urllib.request.urlopen(req, timeout=20).close()
        except Exception:
            pass

    @staticmethod
    def _extract_response_text(resp_obj: dict[str, Any]) -> str:
        if resp_obj.get("status") != "completed" or resp_obj.get("incomplete_details") is not None:
            raise VideoReviewError("OpenAI 未完整生成审片结果")
        output = resp_obj.get("output", [])
        if not isinstance(output, list):
            raise VideoReviewError("OpenAI 审片响应的 output 格式错误")
        chunks: list[str] = []
        for item in output:
            if not isinstance(item, dict) or item.get("status", "completed") != "completed":
                raise VideoReviewError("OpenAI 返回了未完成的审片记录")
            if item.get("type") != "message":
                continue
            contents = item.get("content")
            if not isinstance(contents, list) or not contents:
                raise VideoReviewError("OpenAI 审片消息为空")
            for content in contents:
                if (not isinstance(content, dict) or content.get("type") != "output_text"
                        or not isinstance(content.get("text"), str)):
                    raise VideoReviewError("OpenAI 审片消息被拒绝或格式错误")
                chunks.append(content["text"])
        text = "".join(chunks)
        if "output_text" in resp_obj:
            direct = resp_obj["output_text"]
            if not isinstance(direct, str) or (output and direct.strip() != text.strip()):
                raise VideoReviewError("OpenAI 审片文本无效或与消息冲突")
            return direct
        return text

    def watch(
        self,
        movie: Path,
        *,
        lang: str,
        round_index: int,
        duration_s: float,
        previous_flaws: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if not self.is_configured():
            raise VideoReviewError("未配置 OPENAI_API_KEY")
        prompt = _build_watch_prompt(
            movie,
            lang=lang,
            round_index=round_index,
            duration_s=duration_s,
            previous_flaws=previous_flaws,
            use_read_file_tool=False,
        )
        started = time.monotonic()
        file_id: str | None = None
        with tempfile.TemporaryDirectory(prefix="vagent-vrev-") as tmp:
            video_for_api = prepare_review_proxy(movie, Path(tmp), max_bytes=24_000_000)
            try:
                file_id = self._upload_file(video_for_api)
                payload = {
                    "model": self.model,
                    "tools": [{"type": "video_read", "execution": "server"}],
                    "input": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "input_file", "file_id": file_id},
                                {"type": "input_text", "text": prompt},
                            ],
                        }
                    ],
                }
                req = urllib.request.Request(
                    f"{self.base_url}/responses",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    body = _read_provider_json(resp.read(), self.name)
                text = self._extract_response_text(body)
                parsed = _extract_json_obj(text)
                return normalize_watch_result(parsed, provider=self.name, elapsed_s=time.monotonic() - started)
            except OSError as exc:
                raise VideoReviewError(f"OpenAI video_read 审片调用失败: {exc}") from exc
            finally:
                if file_id:
                    self._delete_file(file_id)


class JsonVideoReviewAdapter(VideoReviewAdapter):
    """Offline reviewed JSON adapter (single dict or per-round list) for deterministic CI & replay."""

    name = "json"

    def __init__(self, json_path: Path) -> None:
        self.json_path = Path(json_path)
        self._rounds: list[Any] | None = None
        self._next_round = 1

    def is_configured(self) -> bool:
        return self.json_path.is_file()

    def watch(
        self,
        movie: Path,
        *,
        lang: str,
        round_index: int,
        duration_s: float,
        previous_flaws: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if type(round_index) is not int or round_index != self._next_round:
            raise VideoReviewError(f"离线审片必须顺次读取，下一轮为第 {self._next_round} 轮")
        if self._rounds is None:
            try:
                raw = _load_review_json(self.json_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, RecursionError) as exc:
                raise VideoReviewError(f"离线审片 JSON 读取失败: {self.json_path}") from exc
            if isinstance(raw, dict) and "rounds" in raw:
                if not isinstance(raw["rounds"], list) or _REVIEW_FIELDS.intersection(raw):
                    raise VideoReviewError("离线审片 JSON 的 rounds 格式错误")
                raw = raw["rounds"]
            self._rounds = raw if isinstance(raw, list) else [raw]
        if round_index > len(self._rounds):
            raise VideoReviewError(f"离线审片 JSON 缺少第 {round_index} 轮记录: {self.json_path}")
        item = self._rounds[round_index - 1]
        if isinstance(item, dict) and "round" in item:
            if type(item["round"]) is not int or item["round"] != round_index:
                raise VideoReviewError(f"离线审片第 {round_index} 轮记录的轮次不匹配")
        result = normalize_watch_result(item, provider=self.name, elapsed_s=0.0)
        self._next_round += 1
        return result


def resolve_video_review_adapter(
    provider: str = "auto",
    *,
    model: str | None = None,
    review_json: Path | None = None,
    timeout: int = DEFAULT_TIMEOUT_S,
) -> VideoReviewAdapter | None:
    """Resolve an audio+video capable review backend cleanly."""
    spec = provider.strip().lower() if isinstance(provider, str) else ""
    if spec not in {"auto", "gemini", "openai", "agy", "json", "off", "none", "disabled"}:
        raise VideoReviewError(f"未知的视频审片后端: {provider!r}")
    if review_json is not None:
        if not Path(review_json).is_file():
            raise VideoReviewError(f"离线审片 JSON 文件不存在: {review_json}")
        return JsonVideoReviewAdapter(Path(review_json))
    if spec == "json":
        raise VideoReviewError("离线审片后端必须指定 review_json")
    if spec in {"off", "none", "disabled"}:
        return None
    if spec == "gemini":
        ad = GeminiVideoReviewAdapter(model=model, timeout=timeout)
        return ad if ad.is_configured() else None
    if spec == "openai":
        ad = OpenAIVideoReviewAdapter(model=model, timeout=timeout)
        return ad if ad.is_configured() else None
    if spec == "agy":
        ad = AgyVideoReviewAdapter(model=model, timeout=timeout)
        return ad if ad.is_configured() else None
    # An installed coding CLI does not opt a project into external review.
    for cls in (GeminiVideoReviewAdapter, OpenAIVideoReviewAdapter):
        ad = cls(model=model, timeout=timeout)
        if ad.is_configured():
            return ad
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Targeted Repair Engine + Route-Aware Re-Renderer
# ─────────────────────────────────────────────────────────────────────────────

def _backup_once(path: Path) -> None:
    bak = path.with_suffix(path.suffix + ".pre_video_review.bak")
    if path.is_file() and not bak.is_file():
        shutil.copy2(path, bak)


def _set_beats_flag(beats_path: Path, name: str, value_literal: str, reason: str, applied: list[dict[str, Any]]) -> None:
    if not beats_path.is_file():
        return
    src = beats_path.read_text(encoding="utf-8")
    pat = re.compile(rf"^{name}\s*=\s*.*$", re.M)
    if pat.search(src):
        updated = pat.sub(f"{name} = {value_literal}", src, count=1)
    else:
        updated = src.rstrip() + f"\n{name} = {value_literal}\n"
    if updated != src:
        _backup_once(beats_path)
        beats_path.write_text(updated, encoding="utf-8")
        applied.append({"file": str(beats_path), "setting": name, "value": value_literal, "reason": reason})


def apply_video_review_repairs(
    folder: Path,
    lang: str,
    flaws: list[dict[str, Any]],
    *,
    max_fixes: int = DEFAULT_MAX_FIXES_PER_ROUND,
    agent_fix: bool = False,
    model: str | None = None,
    timeout: int = DEFAULT_TIMEOUT_S,
) -> list[dict[str, Any]]:
    """Apply safe, reversible targeted repairs for the top flaws from a watch pass."""
    folder = Path(folder).resolve()
    beats_path = folder / "robot2" / "beats.py"
    applied: list[dict[str, Any]] = []
    top_flaws = flaws[:max_fixes]

    for flaw in top_flaws:
        cat = flaw.get("category", "other")
        text = f"{flaw.get('problem', '')} {flaw.get('fix', '')}".lower()
        action = flaw.get("repair_action") or {}
        kind = str(action.get("kind") or "manual")
        params = action.get("params") if isinstance(action.get("params"), dict) else {}

        # 1. Explicit safe beats.py overrides proposed by the reviewer
        if kind == "beats_flag" and params and beats_path.is_file():
            allowed = {
                "SUBTITLE_Y", "SUBTITLE_WIDTH", "SUBTITLE_PANEL", "KINETIC_CAPTIONS",
                "MANIM_SKY_FRAMELESS", "FAST_HOOK", "ROOM_TONE", "BROADCAST_VOICE_POLISH",
                "BREATH_VACUUM", "MICRO_SFX",
            }
            for k, v in params.items():
                if k in allowed and isinstance(v, (bool, int, float)):
                    _set_beats_flag(beats_path, k, repr(v), f"[{flaw['timestamp']}] {flaw['problem']}", applied)

        # 2. Deterministic category-based repairs on Robot projects
        if beats_path.is_file():
            if cat == "caption_layout" or kind == "subtitle_layout":
                if any(w in text for w in ("灰框", "黑框", "panel", "capsule", "box", "底框")):
                    _set_beats_flag(beats_path, "SUBTITLE_PANEL", "False", f"[{flaw['timestamp']}] 去除字幕底框", applied)
                    _set_beats_flag(beats_path, "MANIM_SKY_FRAMELESS", "True", f"[{flaw['timestamp']}] 强制无灰框透明天空图解", applied)
                if any(w in text for w in ("裁切", "越界", "太宽", "clip", "overflow", "safe")):
                    _set_beats_flag(beats_path, "SUBTITLE_WIDTH", "0.78", f"[{flaw['timestamp']}] 收窄字幕宽度防安全区越界", applied)
                if any(w in text for w in ("遮挡", "重叠", "太高", "太低", "overlap")):
                    _set_beats_flag(beats_path, "SUBTITLE_Y", "0.855", f"[{flaw['timestamp']}] 调整字幕垂直避让位置", applied)
            elif cat == "audio_quality" or kind == "audio_remix":
                if any(w in text for w in ("杂音", "底噪", "雨声", "hiss", "noise", "room")):
                    _set_beats_flag(beats_path, "ROOM_TONE", "False", f"[{flaw['timestamp']}] 关闭环境底噪保持干声纯净", applied)
                if any(w in text for w in ("爆音", "齿音", "响度", "音量", "clip", "sibilance", "loud")):
                    _set_beats_flag(beats_path, "BROADCAST_VOICE_POLISH", "True", f"[{flaw['timestamp']}] 启用广播级响度与齿音抑制", applied)
            elif cat == "visual_glitch":
                if any(w in text for w in ("灰框", "黑块", "半透明框", "gray box", "backdrop")):
                    _set_beats_flag(beats_path, "MANIM_SKY_FRAMELESS", "True", f"[{flaw['timestamp']}] 强制无灰框透明天空图解", applied)
            elif cat == "pacing" or kind == "trim_hook":
                if any(w in text for w in ("静音", "空白", "开头太慢", "hook", "slow start")):
                    _set_beats_flag(beats_path, "FAST_HOOK", "True", f"[{flaw['timestamp']}] 启用快速开场裁切", applied)

    # 3. Optional bounded code-fixing pass via local agy CLI when deterministic rules didn't cover the flaws
    if agent_fix and not applied and top_flaws and shutil.which("agy"):
        editable_candidates = [
            p for p in (
                folder / "robot2" / f"manim_sky_{lang}.py",
                folder / "robot2" / "beats.py",
                folder / "storyboard.json",
                folder / "animation.json",
            )
            if p.is_file()
        ]
        if editable_candidates:
            for p in editable_candidates:
                _backup_once(p)
            flaw_lines = "\n".join(
                f"- [{f['timestamp']}] ({f['severity']}/{f['category']}) 问题: {f['problem']} | 改法: {f['fix']}"
                for f in top_flaws
            )
            allowed_list = "\n".join(f"- {p}" for p in editable_candidates)
            fix_prompt = (
                f"你是 vagent 项目的定向修片工程师。请只修改下方允许列表内的工程文件，修复以下最多 {max_fixes} 个视频审片问题：\n"
                f"{flaw_lines}\n\n"
                f"仅允许编辑以下文件（不要改其它任何文件，不要渲染、不要删文件）：\n{allowed_list}\n\n"
                "完成后简短说明你改了哪几个文件、改了什么。"
            )
            cmd = [
                "agy",
                "--prompt",
                fix_prompt,
                "--mode",
                "accept-edits",
                "--add-dir",
                str(folder),
                "--print-timeout",
                f"{timeout}s",
            ]
            if model:
                cmd += ["--model", model]
            before_mtimes = {p: p.stat().st_mtime_ns for p in editable_candidates}
            done = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, text=True, timeout=timeout + 15, check=False)
            if done.returncode == 0:
                for p in editable_candidates:
                    if p.is_file() and p.stat().st_mtime_ns != before_mtimes[p]:
                        applied.append({
                            "file": str(p),
                            "setting": "agent_edit",
                            "value": "modified",
                            "reason": "; ".join(f"[{f['timestamp']}] {f['problem']}" for f in top_flaws),
                        })

    return applied


def detect_project_movie(folder: Path, lang: str = "zh") -> Path | None:
    """Resolve the rendered MP4 for Robot, Animation-Studio, GRACE, Dialogue, or Story projects."""
    from ..delivery import MOVIES

    folder = Path(folder)
    candidates = [folder / rel for rel in MOVIES.get(lang, ()) if (folder / rel).is_file()]
    if len(candidates) > 1:
        raise VideoReviewError("有多个同语言版本，请用 --video 指定本次成片")
    return candidates[0] if candidates else None


def rerender_project_movie(folder: Path, movie: Path, lang: str, *, timeout: int = 1800) -> Path:
    """Re-render the episode movie using its route renderer after repairs."""
    folder = Path(folder).resolve()
    movie = Path(movie).resolve()
    rel = movie.relative_to(folder).as_posix() if movie.is_relative_to(folder) else movie.name
    py = sys.executable

    if rel.startswith("robot2/") or rel.startswith("robot2_"):
        cmd = [py, "-m", "robotfilm.robot_story", str(folder), "--lang", lang, "--skip-antigravity"]
    elif "grace" in rel:
        cmd = [py, "-m", "grace.bridge", "render", str(folder), "--lang", lang]
    elif "dialogue" in rel:
        cmd = [py, "-m", "vagent.cli", "dialogue", "render", str(folder), "--lang", lang]
    elif (folder / "animation.json").is_file():
        cmd = [py, "-m", "vagent.cli", "animation", "render", str(folder)]
    else:
        raise VideoReviewError(f"无法自动识别重渲管线: {rel}")

    env = dict(os.environ)
    env["VAGENT_SKIP_ANTIGRAVITY"] = "1"
    env["VAGENT_REVIEW_RENDER_ONLY"] = "1"  # Never deliver inside a repair subprocess.
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, check=False)
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()[-1200:]
        raise VideoReviewError(f"返修重渲失败 (exit {done.returncode}): {detail}")
    if not movie.is_file() or not movie.stat().st_size:
        raise VideoReviewError(f"重渲后未找到成片: {movie}")
    return movie


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# 带声审片报告 ({report['lang']} · {report['stage']} · {report['provider']})",
        f"影片 SHA-256 `{report.get('movie_sha256', '')}`",
        report.get("message", ""),
        "",
        f"- **结论**: `{report['status']}`（连续无阻塞通过轮次：{report['consecutive_clean_passes']} / {report['clean_passes_required']}）",
        f"- **模型提供方**: `{report['provider']}`",
        f"- **成片**: `{report['movie']}`（{report['video_info'].get('duration_s', 0)}s，含音轨：{'是' if report['video_info'].get('has_audio') else '否'}）",
        f"- **总轮次**: {len(report['rounds'])}（最大允许 {report['max_rounds']} 轮）",
        "",
    ]
    for rnd in report["rounds"]:
        lines.append(f"## 第 {rnd['round']} 轮审看（{rnd['verdict']} · {rnd['elapsed_s']}s）")
        lines.append(f"> {rnd['summary']}")
        lines.append("")
        flaws = rnd.get("flaws") or []
        if not flaws:
            lines.append("- 未发现问题。")
        else:
            lines.append("| 时间戳 | 严重度 | 类别 | 问题 | 改法 |")
            lines.append("|---|---|---|---|---|")
            for f in flaws:
                lines.append(
                    f"| `{f['timestamp']}` | `{f['severity']}` | `{f['category']}` | {f['problem']} | {f['fix']} |"
                )
        repairs = rnd.get("repairs_applied") or []
        if repairs:
            lines.append("")
            lines.append("**本轮已自动应用的修复**：")
            for rep in repairs:
                lines.append(f"- `{Path(rep['file']).name}` · `{rep['setting']} = {rep['value']}`（{rep['reason']}）")
            if rnd.get("rerendered"):
                lines.append("- 已触发重渲并更新 MP4，进入下一轮复看。")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _verified_info(movie):
    """Check both streams before sending media to any reviewer."""
    if movie.is_symlink() or not is_real_mp4(movie):
        raise VideoReviewError("请提供本地正式 MP4 文件")
    info = probe_video_info(movie)
    if not (info["width"] and info["height"] and info["duration_s"] > 0 and info["has_audio"]):
        raise VideoReviewError("带声审片需要有效的视频和音轨")
    cmd = ["ffmpeg", "-nostdin", "-v", "info", "-nostats", "-xerror",
           "-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(movie),
           "-map", "0:V:0", "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-"]
    check = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    peak = re.search(r"max_volume:\s*(-?[0-9.]+) dB", check.stderr)
    if check.returncode or not peak or float(peak[1]) <= -90:
        raise VideoReviewError("无法完整解码音视频，或音轨全程静音")
    return info


def run_video_review_loop(
    folder: Path,
    *,
    lang: str = "zh",
    movie: Path | None = None,
    provider: str = "auto",
    model: str | None = None,
    review_json: Path | None = None,
    submission: Path | None = None,
    stage: str = "final",
    binding: dict | None = None,
    adapter: VideoReviewAdapter | None = None,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
    clean_passes_required: int = DEFAULT_CLEAN_PASSES,
    max_fixes_per_round: int = DEFAULT_MAX_FIXES_PER_ROUND,
    min_severity: str = "high",
    auto_fix: bool = False,
    agent_fix: bool = False,
    rerender: bool = True,
    timeout: int = DEFAULT_TIMEOUT_S,
    repair_fn: Callable[[Path, str, list[dict[str, Any]]], list[dict[str, Any]]] | None = None,
    rerender_fn: Callable[[Path, Path, str], Path] | None = None,
) -> dict[str, Any]:
    """A new attempt first invalidates any previous success, even if interrupted."""
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise VideoReviewError("找不到单集工程目录")
    replay = review_json is not None or isinstance(adapter, JsonVideoReviewAdapter)
    if (replay or submission is not None) and (auto_fix or agent_fix):
        raise VideoReviewError("离线回放和本地审片表不能触发自动返修")
    path, md = report_paths(folder, lang, stage, replay=replay)
    rounds = []
    report = dict(schema_version=SCHEMA_VERSION, stage=stage, binding=binding, lang=lang,
                  status="running", ok=False, folder=str(folder), movie="", video_info={},
                  provider="none", max_rounds=max_rounds, clean_passes_required=clean_passes_required,
                  consecutive_clean_passes=0, rounds=rounds, total_repairs=0,
                  json_path=str(path), md_path=str(md), started_at_ns=time.time_ns())

    def save(status, message=""):
        report.update(status=status, ok=status == "passed", message=message)
        persist(report, _render_markdown(report))
        return report

    with review_lock(folder):
        path.parent.mkdir(parents=True, exist_ok=True)
        save("running")
        try:
            validate_review_limits(max_rounds, clean_passes_required)
            if stage == "preview" and (not binding or auto_fix):
                raise VideoReviewError("请先准备匹配混音的带声预演，预审只记录问题，不自动改动正片")
            if stage == "final" and binding is not None:
                raise VideoReviewError("终审不能复用预演凭据")
            target = Path(movie).absolute() if movie else detect_project_movie(folder, lang)
            if not target or not target.is_file():
                raise VideoReviewError("未找到待审 MP4，请用 --video 指定")
            current = digest(target)
            report.update(movie=str(target), movie_sha256=current)
            if stage == "preview" and binding.get("proxy_sha256") != current:
                raise VideoReviewError("带声预演文件已变更")
            report["video_info"] = _verified_info(target)
            if submission is not None:
                if replay or adapter is not None:
                    raise VideoReviewError("本地审片表请独立提交，返修后重新审看")
                adapter = RecordedReview(submission, report)
                if len(adapter.rows) > clean_passes_required:
                    raise VideoReviewError("审片表轮数超过要求，请核实每轮观察")
            if adapter is None:
                adapter = resolve_video_review_adapter(provider, model=model, review_json=review_json, timeout=timeout)
            if adapter is None:
                return save("unavailable", "无可用审片服务，可用 --template / --submit 提交本地审看记录")
            report.update(provider=adapter.name, model=getattr(adapter, "model", None))
            previous = None
            for index in range(1, max_rounds + 1):
                if digest(target) != current:
                    raise VideoReviewError("审片期间影片发生变化，请重新审看")
                duration = report["video_info"]["duration_s"]
                start = time.monotonic()
                raw = adapter.watch(target, lang=lang, round_index=index, duration_s=duration,
                                    previous_flaws=previous)
                watch = normalize_watch_result(raw, provider=adapter.name, elapsed_s=time.monotonic() - start)
                if digest(target) != current:
                    raise VideoReviewError("审片期间影片发生变化，请重新审看")
                flaws = watch["flaws"]
                if any(f["timestamp_s"] >= duration for f in flaws):
                    raise VideoReviewError("审片问题时间戳超出影片时长")
                blocking = [f for f in flaws if SEVERITY_ORDER[f["severity"]] >= SEVERITY_ORDER[min_severity]]
                row = dict(watch, round=index, movie_sha256=current, blocking_count=len(blocking),
                           repairs_applied=[], rerendered=False)
                if isinstance(adapter, RecordedReview):
                    row["observation"] = {k: raw[k] for k in ("reviewer", "timestamp_s", "picture", "sound")}
                rounds.append(row)
                if watch["verdict"] == "pass" and not flaws and watch["audio_sync_ok"] and watch["motion_smooth_ok"]:
                    report["consecutive_clean_passes"] += 1
                    previous = None
                    if report["consecutive_clean_passes"] >= clean_passes_required:
                        return save("passed", "仅供离线回放，不能用于交付" if replay else "")
                    save("running")
                    continue
                report["consecutive_clean_passes"] = 0
                previous = blocking
                save("running")
                if not auto_fix or index >= max_rounds or not previous:
                    break
                if repair_fn is not None:
                    repairs = repair_fn(folder, lang, previous[:max_fixes_per_round])
                else:
                    repairs = apply_video_review_repairs(folder, lang, previous, max_fixes=max_fixes_per_round,
                                                         agent_fix=agent_fix, model=model, timeout=timeout)
                row["repairs_applied"] = repairs
                report["total_repairs"] += len(repairs)
                if not repairs or not rerender:
                    break
                new = Path((rerender_fn or rerender_project_movie)(folder, target, lang)).absolute()
                if new != target or not new.is_file() or digest(new) == current:
                    raise VideoReviewError("返修未更新指定影片，请重渲后复审")
                current = digest(new)
                row["rerendered"] = True
                report.update(movie_sha256=current, video_info=_verified_info(new))
                save("running")
            return save("needs_fix", "发现问题或通过轮数不足，修订后请重新审看")
        except Exception as exc:
            save("error", f"审片中断（{type(exc).__name__}），本次未通过")
            if isinstance(exc, VideoReviewError):
                raise
            raise VideoReviewError(f"审片失败（{type(exc).__name__}），请检查素材或审片输入") from exc


def ensure_video_review(folder, movie, lang, *, provider="auto", allow_model=True, auto_fix=False,
                        agent_fix=False, max_rounds=3, clean_passes_required=2, stage="final", binding=None):
    """Reuse only a current pass. A disabled or failed model never grants approval."""
    validate_review_limits(max_rounds, clean_passes_required)
    options = dict(stage=stage, binding=binding)
    try:
        return require_video_review(folder, movie, lang, minimum=clean_passes_required, **options)
    except VideoReviewError:
        if not allow_model or provider in ("off", "disabled", "none"):
            raise
    try:
        result = run_video_review_loop(folder, lang=lang, movie=movie, provider=provider, auto_fix=auto_fix,
                                       agent_fix=agent_fix, max_rounds=max_rounds,
                                       clean_passes_required=clean_passes_required, **options)
        if not result["ok"]:
            raise VideoReviewError(f"{result['message']}。详见 {result['md_path']}")
    except VideoReviewError as exc:
        raise VideoReviewError(f"{exc}。请运行 {command(folder, movie, lang, stage)}") from exc
    return require_video_review(folder, movie, lang, minimum=clean_passes_required, **options)
