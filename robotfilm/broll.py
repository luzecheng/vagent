"""Optional real-screen B-roll overlays for Robot episodes.

The clip is visual evidence only: its audio is never mixed into the episode.
Beats can declare ``BROLL_CLIPS = {shot_id: path_or_spec}``; frames are cached
under ``robot2/broll/<lang>/`` and composited as a small picture-in-picture.
Missing clips or ffmpeg failures are non-fatal and leave the normal diagram
layer in place.
"""

from __future__ import annotations

import base64
import hashlib
import html as html_lib
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def _spec(value):
    if isinstance(value, str):
        return {"path": value}
    return dict(value or {})


def prepare(folder: Path, lang: str, clips: dict | None, fps: int = 30) -> dict[int, dict]:
    if not clips:
        return {}
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {}
    out = {}
    root = folder / "robot2" / "broll" / lang
    root.mkdir(parents=True, exist_ok=True)
    for raw_id, raw in clips.items():
        shot_id = int(raw_id)
        spec = _spec(raw)
        source = Path(spec.get("path", ""))
        if not source.is_absolute():
            source = folder / source
        if not source.is_file():
            continue
        digest = hashlib.sha256(f"{source}:{source.stat().st_mtime_ns}:{spec}".encode()).hexdigest()[:12]
        frame_dir = root / f"shot_{shot_id:03d}_{digest}"
        frames = sorted(frame_dir.glob("frame_*.png"))
        if not frames:
            frame_dir.mkdir(parents=True, exist_ok=True)
            scale = int(spec.get("width", 420))
            result = subprocess.run([
                ffmpeg, "-v", "error", "-y", "-i", str(source),
                "-vf", f"fps={float(spec.get('fps', fps))},scale={scale}:-2:flags=lanczos",
                str(frame_dir / "frame_%06d.png"),
            ], capture_output=True, text=True)
            if result.returncode != 0:
                continue
            frames = sorted(frame_dir.glob("frame_*.png"))
        if frames:
            out[shot_id] = {
                "frames": [str(p) for p in frames],
                "fps": float(spec.get("fps", fps)),
                "x": float(spec.get("x", 0.55)),
                "y": float(spec.get("y", 0.12)),
                "width": float(spec.get("width", 420)),
                "alpha": float(spec.get("alpha", 0.96)),
                "label": str(spec.get("label", "")),
            }
    (root / "selection.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 4-Second GenAI Hero B-Roll Slot Plugin (Veo 3 / Kling 3 / Seedance / Wan 2.x)
# Golden Rule: Never generate an entire episode via T2V — insert at most 1–2
# short 2.5–5.0s text-free cinematic Hero B-Roll clips (opening hook / climax),
# composite deterministic kinetic typography on top, and zoom-out cleanly into
# the 3D robot stage.
# ─────────────────────────────────────────────────────────────────────────────

HERO_BROLL_MIN_SECONDS = 2.5
HERO_BROLL_MAX_SECONDS = 5.0
HERO_BROLL_DEFAULT_SECONDS = 4.0
HERO_BROLL_MAX_SLOTS = 2

HERO_BROLL_PROVIDERS: tuple[str, ...] = (
    "veo3",
    "kling3",
    "seedance",
    "wan_local",
    "local_clip",
    "blender_physics",
    "procedural",
)

HERO_NO_TEXT_GUARD = (
    "no text, no words, no numbers, no subtitles, no logos, no watermarks, "
    "clean dark atmospheric negative space in upper-middle frame for deterministic typography"
)

HERO_NEGATIVE_PROMPT = (
    "text, letters, typography, Chinese characters, watermark, logo, UI, HUD numbers, "
    "cartoon faces, distorted geometry, flicker, jump cut, low resolution"
)


def clamp_hero_duration(duration: float | None) -> float:
    """Enforce the 2026 golden rule: Hero B-Roll slots stay strictly within 2.5s–5.0s."""
    if duration is None:
        return HERO_BROLL_DEFAULT_SECONDS
    val = float(duration)
    return round(max(HERO_BROLL_MIN_SECONDS, min(HERO_BROLL_MAX_SECONDS, val)), 3)


def enforce_no_text_prompt(prompt: str) -> str:
    """Ensure every Hero B-Roll prompt explicitly excludes embedded text and watermarks."""
    clean = (prompt or "").strip().rstrip(".")
    lower = clean.lower()
    if "no text" in lower and "no watermark" in lower:
        return clean
    if not clean:
        return HERO_NO_TEXT_GUARD
    return f"{clean}. {HERO_NO_TEXT_GUARD}"


def build_hero_broll_prompt(
    script_text: str,
    title: str = "",
    *,
    world_theme: str = "quantum_vault",
    slot: str = "opening_hook",
    duration: float = HERO_BROLL_DEFAULT_SECONDS,
    aspect_ratio: str = "9:16",
    custom_prompt: str | None = None,
) -> dict[str, Any]:
    """Build a topic-adaptive, text-free cinematic prompt for a 3–4s GenAI Hero B-Roll slot."""
    dur = clamp_hero_duration(duration)
    combined = f"{title}\n{script_text}".lower()

    if custom_prompt and custom_prompt.strip():
        visual = custom_prompt.strip()
    elif any(k in combined for k in ("量子", "比特币", "密码学", "签名", "quantum", "bitcoin", "cryptograph")):
        visual = (
            "Ultra-cinematic 9:16 vertical establishing shot of deep cobalt-blue and luminous molten-gold "
            "quantum light beam pulses scanning across a colossal obsidian cryptographic vault chamber, "
            "floating crystalline glass monoliths, subtle volumetric light shafts, specular wet-mirror floor "
            "reflections, shallow depth of field, slow authoritative dolly-in, high-contrast filmic grade"
        )
    elif world_theme == "editorial_studio":
        visual = (
            "Ultra-cinematic 9:16 vertical minimalist monochrome architectural film studio, matte graphite walls, "
            "diffused overhead Keynote softbox light shafts, subtle crimson horizon accent bar, polished dark slate "
            "floor reflections, fine 35mm film grain, slow authoritative dolly-in, shallow depth of field"
        )
    elif world_theme == "macro_warroom":
        visual = (
            "Ultra-cinematic 9:16 vertical strategic geopolitical command room bathed in obsidian emerald and "
            "molten amber light, suspended holographic latitude-longitude wireframe globe slowly rotating above "
            "a dark radar sandtable floor, drifting telemetry sparks, slow push-in, shallow depth of field"
        )
    elif world_theme == "zen_ink_pavilion":
        visual = (
            "Ultra-cinematic 9:16 vertical Eastern sumi-e ink-wash mountain sanctuary veiled in luminous Xuan-paper "
            "morning mist, layered ink mountain silhouettes, distant classical pavilion on a ridge, calm mirror lake "
            "with gentle concentric ripples, serene slow gliding camera, shallow depth of field"
        )
    elif world_theme == "cloud_observatory":
        visual = "Astronomical observatory above a sea of clouds, moving brass armillary, sunrise through copper arches"
    elif world_theme == "bio_horizon":
        visual = (
            "Ultra-cinematic 9:16 vertical luminous Nordic life-sciences glass cleanroom dome, ice-white and bio-mint "
            "volumetric Tyndall overhead light beams, floating translucent double-helix micro-particles, frosted glass "
            "floor reflections, calm precision dolly-in, shallow depth of field"
        )
    elif world_theme == "morning_metropolis":
        visual = (
            "Ultra-cinematic 9:16 vertical sunlit early-morning modern glass metropolis terrace overlooking "
            "razor-sharp coastal skyscraper skyline bathed in crisp golden sunrise light and clear cerulean sky, "
            "warm architectural granite pavers, gentle camera push-in, shallow depth of field"
        )
    elif world_theme == "rainy_metropolis" or any(k in combined for k in ("金融", "周期", "经济", "市场", "finance", "market")):
        visual = (
            "Ultra-cinematic 9:16 vertical rain-drenched midnight metropolis rooftop overlooking distant "
            "bokeh amber and cyan skyline towers, shimmering wet glass reflections, drifting mist and light "
            "rain streaks, slow atmospheric push-in, anamorphic shallow depth of field"
        )
    elif world_theme == "warm_atelier" or any(k in combined for k in ("读书", "教育", "思维", "心理", "learning", "atelier")):
        visual = (
            "Ultra-cinematic 9:16 vertical warm amber sunset colonnade study hall, volumetric golden sunbeams "
            "slicing through tall stone arches, floating luminous dust motes, deep walnut reflections, "
            "serene gliding dolly-in, shallow depth of field"
        )
    elif world_theme == "quantum_vault":
        visual = (
            "Ultra-cinematic 9:16 vertical futuristic obsidian tech vault bathed in deep sapphire and warm gold "
            "volumetric light columns, rotating crystalline energy rings, glossy mirror floor reflections, "
            "slow camera push-in, shallow depth of field"
        )
    else:
        visual = (
            "Ultra-cinematic 9:16 vertical midnight cedar sanctuary veiled in gentle silver forest mist, "
            "warm amber lantern glow diffusing through towering pines onto wet dark stone, soft floating "
            "light particles, serene slow push-in, shallow depth of field"
        )

    return {
        "prompt": enforce_no_text_prompt(visual),
        "negative_prompt": HERO_NEGATIVE_PROMPT,
        "world_theme": world_theme,
        "slot": slot,
        "duration": dur,
        "aspect_ratio": aspect_ratio,
    }


@dataclass
class HeroBrollRequest:
    prompt: str
    negative_prompt: str
    duration: float = HERO_BROLL_DEFAULT_SECONDS
    width: int = 1080
    height: int = 1920
    fps: int = 30
    aspect_ratio: str = "9:16"
    world_theme: str = "quantum_vault"
    slot: str = "opening_hook"
    local_path: str | None = None
    seed: int | None = None
    physics_scene: str | None = None
    scene_params: dict[str, Any] | None = None
    samples: int | None = None


class HeroBrollProvider:
    """Base protocol for pluggable 4-second Hero B-Roll providers."""

    name: str = "base"

    def is_configured(self) -> bool:
        return False

    def generate(self, req: HeroBrollRequest, out_mp4: Path) -> dict[str, Any]:
        raise NotImplementedError


def _http_json(url: str, payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 60) -> dict[str, Any]:
    req_headers = {"Content-Type": "application/json", **(headers or {})}
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, dest: Path, headers: dict[str, str] | None = None, timeout: int = 120) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        dest.write_bytes(resp.read())


def _normalize_video_clip(src: Path, dst: Path, *, width: int, height: int, duration: float, fps: int) -> None:
    """Trim, scale-crop to portrait 9:16, strip audio, and encode clean H.264 MP4."""
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    dst.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,fps={fps}"
    )
    subprocess.run(
        [
            ffmpeg, "-v", "error", "-y",
            "-i", str(src),
            "-t", f"{duration:.3f}",
            "-an",
            "-vf", vf,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "veryfast",
            "-movflags", "+faststart",
            str(dst),
        ],
        check=True,
    )


class Veo3Provider(HeroBrollProvider):
    """Google Veo 3 Text-to-Video API adapter (uses VEO_API_KEY or GOOGLE_API_KEY)."""

    name = "veo3"

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("VEO_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        self.model = model or os.environ.get("VEO_MODEL") or "veo-3.0-generate-preview"

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def build_payload(self, req: HeroBrollRequest) -> dict[str, Any]:
        return {
            "instances": [{"prompt": enforce_no_text_prompt(req.prompt)}],
            "parameters": {
                "aspectRatio": req.aspect_ratio,
                "durationSeconds": int(round(clamp_hero_duration(req.duration))),
                "negativePrompt": req.negative_prompt,
                "personGeneration": "dont_allow",
            },
        }

    def generate(self, req: HeroBrollRequest, out_mp4: Path) -> dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("Veo3Provider requires VEO_API_KEY or GOOGLE_API_KEY")
        base = "https://generativelanguage.googleapis.com/v1beta"
        endpoint = f"{base}/models/{self.model}:predictLongRunning?key={self.api_key}"
        op = _http_json(endpoint, self.build_payload(req))
        op_name = op.get("name")
        if not op_name:
            raise RuntimeError(f"Veo 3 did not return operation name: {op}")
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            status = _http_json(f"{base}/{op_name}?key={self.api_key}")
            if status.get("done"):
                if status.get("error"):
                    raise RuntimeError(f"Veo 3 generation failed: {status['error']}")
                samples = (
                    status.get("response", {})
                    .get("generateVideoResponse", {})
                    .get("generatedSamples", [])
                )
                video_uri = samples[0]["video"]["uri"] if samples else None
                if not video_uri:
                    raise RuntimeError(f"Veo 3 response missing video URI: {status}")
                raw_path = out_mp4.with_suffix(".raw.mp4")
                sep = "&" if "?" in video_uri else "?"
                _download_file(f"{video_uri}{sep}key={self.api_key}", raw_path)
                _normalize_video_clip(
                    raw_path, out_mp4, width=req.width, height=req.height,
                    duration=clamp_hero_duration(req.duration), fps=req.fps,
                )
                raw_path.unlink(missing_ok=True)
                return {"provider": self.name, "model": self.model, "video": str(out_mp4)}
            time.sleep(5)
        raise TimeoutError("Veo 3 generation timed out after 300s")


class Kling3Provider(HeroBrollProvider):
    """Kling 3 Text-to-Video API adapter (uses KLING_API_KEY)."""

    name = "kling3"

    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("KLING_API_KEY") or ""
        self.base_url = (base_url or os.environ.get("KLING_API_BASE") or "https://api.klingai.com/v1/videos/text2video").rstrip("/")
        self.model = model or os.environ.get("KLING_MODEL") or "kling-v3"

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def build_payload(self, req: HeroBrollRequest) -> dict[str, Any]:
        return {
            "model_name": self.model,
            "prompt": enforce_no_text_prompt(req.prompt),
            "negative_prompt": req.negative_prompt,
            "aspect_ratio": req.aspect_ratio,
            "duration": str(int(round(clamp_hero_duration(req.duration)))),
            "mode": "pro",
        }

    def generate(self, req: HeroBrollRequest, out_mp4: Path) -> dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("Kling3Provider requires KLING_API_KEY")
        headers = {"Authorization": f"Bearer {self.api_key}"}
        created = _http_json(self.base_url, self.build_payload(req), headers=headers)
        task_id = (created.get("data") or {}).get("task_id")
        if not task_id:
            raise RuntimeError(f"Kling 3 missing task_id: {created}")
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            res = _http_json(f"{self.base_url}/{task_id}", headers=headers)
            data = res.get("data") or {}
            state = str(data.get("task_status") or "").lower()
            if state == "succeed":
                videos = (data.get("task_result") or {}).get("videos") or []
                if not videos or not videos[0].get("url"):
                    raise RuntimeError(f"Kling 3 succeed without URL: {res}")
                raw_path = out_mp4.with_suffix(".raw.mp4")
                _download_file(videos[0]["url"], raw_path)
                _normalize_video_clip(
                    raw_path, out_mp4, width=req.width, height=req.height,
                    duration=clamp_hero_duration(req.duration), fps=req.fps,
                )
                raw_path.unlink(missing_ok=True)
                return {"provider": self.name, "model": self.model, "video": str(out_mp4)}
            if state == "failed":
                raise RuntimeError(f"Kling 3 generation failed: {data}")
            time.sleep(5)
        raise TimeoutError("Kling 3 generation timed out after 300s")


class SeedanceProvider(HeroBrollProvider):
    """Seedance (Volcano Engine Ark) Text-to-Video API adapter (uses SEEDANCE_API_KEY or ARK_API_KEY)."""

    name = "seedance"

    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("SEEDANCE_API_KEY") or os.environ.get("ARK_API_KEY") or ""
        self.base_url = (
            base_url
            or os.environ.get("SEEDANCE_API_BASE")
            or "https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks"
        ).rstrip("/")
        self.model = model or os.environ.get("SEEDANCE_MODEL") or "seedance-1-5-pro"

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def build_payload(self, req: HeroBrollRequest) -> dict[str, Any]:
        dur = int(round(clamp_hero_duration(req.duration)))
        return {
            "model": self.model,
            "content": [
                {
                    "type": "text",
                    "text": f"{enforce_no_text_prompt(req.prompt)} --ratio {req.aspect_ratio} --dur {dur}",
                }
            ],
        }

    def generate(self, req: HeroBrollRequest, out_mp4: Path) -> dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("SeedanceProvider requires SEEDANCE_API_KEY or ARK_API_KEY")
        headers = {"Authorization": f"Bearer {self.api_key}"}
        created = _http_json(self.base_url, self.build_payload(req), headers=headers)
        task_id = created.get("id")
        if not task_id:
            raise RuntimeError(f"Seedance missing task id: {created}")
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            res = _http_json(f"{self.base_url}/{task_id}", headers=headers)
            state = str(res.get("status") or "").lower()
            if state == "succeeded":
                video_url = (res.get("content") or {}).get("video_url")
                if not video_url:
                    raise RuntimeError(f"Seedance succeeded without video_url: {res}")
                raw_path = out_mp4.with_suffix(".raw.mp4")
                _download_file(video_url, raw_path)
                _normalize_video_clip(
                    raw_path, out_mp4, width=req.width, height=req.height,
                    duration=clamp_hero_duration(req.duration), fps=req.fps,
                )
                raw_path.unlink(missing_ok=True)
                return {"provider": self.name, "model": self.model, "video": str(out_mp4)}
            if state in {"failed", "cancelled"}:
                raise RuntimeError(f"Seedance generation failed: {res}")
            time.sleep(5)
        raise TimeoutError("Seedance generation timed out after 300s")


class WanLocalProvider(HeroBrollProvider):
    """Local Wan 2.x Text-to-Video HTTP server adapter (uses WAN_LOCAL_URL)."""

    name = "wan_local"

    def __init__(self, endpoint_url: str | None = None, model: str | None = None) -> None:
        self.endpoint_url = (endpoint_url or os.environ.get("WAN_LOCAL_URL") or "").strip()
        self.model = model or os.environ.get("WAN_LOCAL_MODEL") or "wan2.2-t2v"

    def is_configured(self) -> bool:
        return bool(self.endpoint_url)

    def build_payload(self, req: HeroBrollRequest) -> dict[str, Any]:
        return {
            "model": self.model,
            "prompt": enforce_no_text_prompt(req.prompt),
            "negative_prompt": req.negative_prompt,
            "width": req.width,
            "height": req.height,
            "fps": req.fps,
            "duration": clamp_hero_duration(req.duration),
            "seed": req.seed,
        }

    def generate(self, req: HeroBrollRequest, out_mp4: Path) -> dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("WanLocalProvider requires WAN_LOCAL_URL")
        res = _http_json(self.endpoint_url, self.build_payload(req), timeout=300)
        raw_path = out_mp4.with_suffix(".raw.mp4")
        if res.get("video_path") and Path(res["video_path"]).is_file():
            raw_path.write_bytes(Path(res["video_path"]).read_bytes())
        elif res.get("video_base64"):
            raw_path.write_bytes(base64.b64decode(res["video_base64"]))
        elif res.get("video_url"):
            _download_file(res["video_url"], raw_path)
        else:
            raise RuntimeError(f"Wan local endpoint returned unsupported response: {res}")
        _normalize_video_clip(
            raw_path, out_mp4, width=req.width, height=req.height,
            duration=clamp_hero_duration(req.duration), fps=req.fps,
        )
        raw_path.unlink(missing_ok=True)
        return {"provider": self.name, "model": self.model, "video": str(out_mp4)}


class LocalClipProvider(HeroBrollProvider):
    """Normalize a pre-rendered or user-supplied local Hero B-Roll clip cleanly to 9:16."""

    name = "local_clip"

    def is_configured(self) -> bool:
        return True

    def generate(self, req: HeroBrollRequest, out_mp4: Path) -> dict[str, Any]:
        if not req.local_path or not Path(req.local_path).is_file():
            raise FileNotFoundError(f"Local Hero B-Roll clip not found: {req.local_path}")
        _normalize_video_clip(
            Path(req.local_path),
            out_mp4,
            width=req.width,
            height=req.height,
            duration=clamp_hero_duration(req.duration),
            fps=req.fps,
        )
        return {"provider": self.name, "source": str(req.local_path), "video": str(out_mp4)}


_PROCEDURAL_PALETTES: dict[str, dict[str, str]] = {
    "quantum_vault": {
        "bg0": "#020617",
        "bg1": "#081430",
        "bg2": "#0c224a",
        "beam_a": "#38bdf8",
        "beam_b": "#fbbf24",
        "vault_edge": "#60a5fa",
        "accent": "#f59e0b",
    },
    "rainy_metropolis": {
        "bg0": "#05070f",
        "bg1": "#111827",
        "bg2": "#1e293b",
        "beam_a": "#f59e0b",
        "beam_b": "#38bdf8",
        "vault_edge": "#94a3b8",
        "accent": "#fb7185",
    },
    "cloud_observatory": {
        "bg0": "#071527", "bg1": "#174159", "bg2": "#482e30",
        "beam_a": "#f8b35a", "beam_b": "#72e3fe", "vault_edge": "#fde4b3", "accent": "#ffcf80",
    },
    "morning_metropolis": {
        "bg0": "#0f2444",
        "bg1": "#1f4270",
        "bg2": "#366092",
        "beam_a": "#7dd3fc",
        "beam_b": "#fcd34d",
        "vault_edge": "#bae6fd",
        "accent": "#34e8b8",
    },
    "warm_atelier": {
        "bg0": "#120b06",
        "bg1": "#26170d",
        "bg2": "#3b2415",
        "beam_a": "#fbbf24",
        "beam_b": "#fb923c",
        "vault_edge": "#fde68a",
        "accent": "#f59e0b",
    },
    "midnight_forest": {
        "bg0": "#030b14",
        "bg1": "#091a2a",
        "bg2": "#102a3d",
        "beam_a": "#34d399",
        "beam_b": "#fbbf24",
        "vault_edge": "#6ee7b7",
        "accent": "#fbbf24",
    },
    "editorial_studio": {
        "bg0": "#0b0c10",
        "bg1": "#181a20",
        "bg2": "#272a32",
        "beam_a": "#f8fafc",
        "beam_b": "#e11d48",
        "vault_edge": "#cbd5e1",
        "accent": "#f43f5e",
    },
    "macro_warroom": {
        "bg0": "#020907",
        "bg1": "#081c16",
        "bg2": "#103025",
        "beam_a": "#10b981",
        "beam_b": "#f59e0b",
        "vault_edge": "#34d399",
        "accent": "#fbbf24",
    },
    "zen_ink_pavilion": {
        "bg0": "#12181c",
        "bg1": "#232e34",
        "bg2": "#3d4d52",
        "beam_a": "#e7e5d8",
        "beam_b": "#a7d7c5",
        "vault_edge": "#cbd5d1",
        "accent": "#e2d4b7",
    },
    "bio_horizon": {
        "bg0": "#071620",
        "bg1": "#102e3e",
        "bg2": "#1d4f60",
        "beam_a": "#e0f7ff",
        "beam_b": "#5eead4",
        "vault_edge": "#99f6e4",
        "accent": "#38bdf8",
    },
}


def build_procedural_hero_html(
    *,
    width: int = 1080,
    height: int = 1920,
    duration: float = HERO_BROLL_DEFAULT_SECONDS,
    world_theme: str = "quantum_vault",
) -> str:
    """Build a zero-text cinematic Canvas2D Hero B-Roll scene (e.g. Quantum Vault Beam Scan).

    Designed with deliberate dark negative space in the upper-middle third so deterministic
    kinetic headlines composite cleanly on top with zero visual clutter.
    """
    pal = _PROCEDURAL_PALETTES.get(world_theme, _PROCEDURAL_PALETTES["quantum_vault"])
    dur = clamp_hero_duration(duration)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  html, body {{ width: {width}px; height: {height}px; overflow: hidden; background: {pal['bg0']}; }}
  canvas {{ display: block; width: {width}px; height: {height}px; }}
</style>
</head>
<body>
<canvas id="c" width="{width}" height="{height}"></canvas>
<script>
(function() {{
  const CW = {width}, CH = {height}, W = 1080, H = 1920, DUR = {dur:.4f};
  const canvas = document.getElementById("c");
  const ctx = canvas.getContext("2d");

  // Deterministic pseudo-random dust/sparks so every frame seek is 100% reproducible
  const sparks = [];
  let seed = 42071;
  function rand() {{
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  }}
  for (let i = 0; i < 84; i++) {{
    sparks.push({{
      x: rand(),
      y: rand(),
      r: 1.4 + rand() * 3.8,
      speedY: 0.015 + rand() * 0.045,
      phase: rand() * Math.PI * 2,
      gold: rand() > 0.48,
    }});
  }}

  function renderFrame(tSec) {{
    const p = Math.max(0, Math.min(1, tSec / DUR));
    // Slow cinematic dolly-in camera scale (1.00 -> 1.09)
    const camScale = 1.0 + p * 0.09;
    const cx = W * 0.5;
    const vaultY = H * 0.62;

    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, CW, CH);
    ctx.scale(CW / W, CH / H);

    // 1. Deep sapphire-obsidian atmospheric vault backdrop
    const bg = ctx.createRadialGradient(cx, vaultY * 0.92, 60, cx, H * 0.45, H * 0.88);
    bg.addColorStop(0.0, "{pal['bg2']}");
    bg.addColorStop(0.42, "{pal['bg1']}");
    bg.addColorStop(1.0, "{pal['bg0']}");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    ctx.translate(cx, vaultY);
    ctx.scale(camScale, camScale);
    ctx.translate(-cx, -vaultY);

    // 2. Volumetric god rays from top vault aperture
    for (let i = -3; i <= 3; i++) {{
      const angle = i * 0.14 + Math.sin(p * Math.PI * 1.4 + i) * 0.03;
      ctx.save();
      ctx.translate(cx + i * 110, -80);
      ctx.rotate(angle);
      const rg = ctx.createLinearGradient(0, 0, 0, H * 1.15);
      rg.addColorStop(0, i % 2 === 0 ? "rgba(56,189,248,0.16)" : "rgba(251,191,36,0.12)");
      rg.addColorStop(0.55, "rgba(56,189,248,0.04)");
      rg.addColorStop(1, "rgba(2,6,23,0)");
      ctx.fillStyle = rg;
      ctx.beginPath();
      ctx.moveTo(-48, 0);
      ctx.lineTo(48, 0);
      ctx.lineTo(190, H * 1.15);
      ctx.lineTo(-190, H * 1.15);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    }}

    // 3. Perspective obsidian cryptographic vault monolith pillars (left & right cathedral flanks)
    for (let side of [-1, 1]) {{
      for (let k = 0; k < 4; k++) {{
        const depth = k / 3;
        const px = cx + side * (W * (0.24 + depth * 0.25));
        const pw = 56 + depth * 72;
        const ph = H * (0.58 + depth * 0.28);
        const py = vaultY - ph * 0.56;
        const pg = ctx.createLinearGradient(px - pw / 2, py, px + pw / 2, py);
        pg.addColorStop(0, "rgba(4, 10, 24, 0.94)");
        pg.addColorStop(0.5, "rgba(15, 29, 58, 0.86)");
        pg.addColorStop(1, "rgba(4, 10, 24, 0.95)");
        ctx.fillStyle = pg;
        ctx.fillRect(px - pw / 2, py, pw, ph);

        // Luminous gold/cyan edge rim caught by the sweeping quantum beam
        const edgeX = side < 0 ? px + pw / 2 - 2 : px - pw / 2;
        const rimAlpha = 0.22 + 0.45 * Math.max(0, Math.sin(p * Math.PI * 2.5 - k * 0.7));
        ctx.fillStyle = k % 2 === 0
          ? `rgba(251, 191, 36, ${{rimAlpha.toFixed(3)}})`
          : `rgba(56, 189, 248, ${{rimAlpha.toFixed(3)}})`;
        ctx.fillRect(edgeX, py + 24, 3, ph - 48);
      }}
    }}

    // 4. Giant Cryptographic Vault Core — concentric rotating obsidian-and-gold mechanical rings
    const ringCount = 5;
    for (let rIdx = 0; rIdx < ringCount; rIdx++) {{
      const rad = 128 + rIdx * 62;
      const rot = (rIdx % 2 === 0 ? 1 : -1) * (p * Math.PI * (0.45 + rIdx * 0.16) + rIdx * 0.9);
      ctx.save();
      ctx.translate(cx, vaultY);
      ctx.rotate(rot);

      // Base crystalline ring
      ctx.strokeStyle = rIdx % 2 === 0 ? "rgba(56, 189, 248, 0.44)" : "rgba(251, 191, 36, 0.52)";
      ctx.lineWidth = rIdx === 0 ? 5 : 2.5;
      ctx.beginPath();
      ctx.arc(0, 0, rad, 0, Math.PI * 2);
      ctx.stroke();

      // Segmented cryptographic lock arcs
      const segs = 6 + rIdx * 2;
      for (let s = 0; s < segs; s++) {{
        const a0 = (s / segs) * Math.PI * 2;
        const a1 = a0 + (Math.PI * 2 / segs) * 0.52;
        ctx.strokeStyle = (s + rIdx) % 3 === 0 ? "rgba(251, 191, 36, 0.82)" : "rgba(96, 165, 250, 0.55)";
        ctx.lineWidth = rIdx === 1 ? 8 : 4.5;
        ctx.beginPath();
        ctx.arc(0, 0, rad, a0, a1);
        ctx.stroke();
      }}
      ctx.restore();
    }}

    // Core luminous hexagonal crystal heart
    ctx.save();
    ctx.translate(cx, vaultY);
    const pulse = 0.88 + 0.18 * Math.sin(p * Math.PI * 4.0);
    const coreGlow = ctx.createRadialGradient(0, 0, 8, 0, 0, 170 * pulse);
    coreGlow.addColorStop(0, "rgba(254, 243, 199, 0.96)");
    coreGlow.addColorStop(0.28, "rgba(251, 191, 36, 0.72)");
    coreGlow.addColorStop(0.62, "rgba(56, 189, 248, 0.30)");
    coreGlow.addColorStop(1, "rgba(2, 6, 23, 0)");
    ctx.fillStyle = coreGlow;
    ctx.beginPath();
    ctx.arc(0, 0, 170 * pulse, 0, Math.PI * 2);
    ctx.fill();

    // Faceted inner octagon shield
    ctx.rotate(p * 0.65);
    ctx.strokeStyle = "rgba(254, 240, 138, 0.92)";
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    for (let v = 0; v < 8; v++) {{
      const ang = (v / 8) * Math.PI * 2;
      const vx = Math.cos(ang) * 74;
      const vy = Math.sin(ang) * 74;
      if (v === 0) ctx.moveTo(vx, vy); else ctx.lineTo(vx, vy);
    }}
    ctx.closePath();
    ctx.stroke();
    ctx.restore();

    // 5. Quantum Beam Pulse Sweep scanning vertically & diagonally across the vault!
    const scanY = H * (0.28 + 0.54 * (0.5 - 0.5 * Math.cos(p * Math.PI * 2.0)));
    const scanGrad = ctx.createLinearGradient(0, scanY - 120, 0, scanY + 120);
    scanGrad.addColorStop(0, "rgba(56, 189, 248, 0)");
    scanGrad.addColorStop(0.45, "rgba(56, 189, 248, 0.24)");
    scanGrad.addColorStop(0.50, "rgba(254, 240, 138, 0.92)");
    scanGrad.addColorStop(0.55, "rgba(251, 191, 36, 0.28)");
    scanGrad.addColorStop(1, "rgba(56, 189, 248, 0)");
    ctx.fillStyle = scanGrad;
    ctx.fillRect(0, scanY - 120, W, 240);

    // Crisp razor laser core line + anamorphic flare
    ctx.fillStyle = "rgba(255, 251, 235, 0.92)";
    ctx.fillRect(0, scanY - 2, W, 4);
    const flare = ctx.createRadialGradient(cx, scanY, 6, cx, scanY, 260);
    flare.addColorStop(0, "rgba(254, 249, 195, 0.85)");
    flare.addColorStop(0.35, "rgba(56, 189, 248, 0.36)");
    flare.addColorStop(1, "rgba(56, 189, 248, 0)");
    ctx.fillStyle = flare;
    ctx.beginPath();
    ctx.ellipse(cx, scanY, 340, 48, 0, 0, Math.PI * 2);
    ctx.fill();

    // 6. Glossy wet-obsidian mirror floor reflection in bottom 24%
    const floorY = H * 0.78;
    const floorGrad = ctx.createLinearGradient(0, floorY, 0, H);
    floorGrad.addColorStop(0, "rgba(8, 20, 48, 0.78)");
    floorGrad.addColorStop(0.4, "rgba(3, 8, 22, 0.94)");
    floorGrad.addColorStop(1, "rgba(2, 5, 14, 0.99)");
    ctx.fillStyle = floorGrad;
    ctx.fillRect(0, floorY, W, H - floorY);

    // Perspective mirror grid lines on floor
    ctx.strokeStyle = "rgba(96, 165, 250, 0.16)";
    ctx.lineWidth = 1.5;
    for (let i = -6; i <= 6; i++) {{
      ctx.beginPath();
      ctx.moveTo(cx + i * 44, floorY);
      ctx.lineTo(cx + i * 240, H);
      ctx.stroke();
    }}
    const reflGlow = ctx.createRadialGradient(cx, floorY + 55, 20, cx, floorY + 90, 380);
    reflGlow.addColorStop(0, "rgba(251, 191, 36, 0.34)");
    reflGlow.addColorStop(0.45, "rgba(56, 189, 248, 0.18)");
    reflGlow.addColorStop(1, "rgba(2, 6, 23, 0)");
    ctx.fillStyle = reflGlow;
    ctx.fillRect(0, floorY, W, H - floorY);

    // 7. Floating luminous quantum dust motes
    for (let sp of sparks) {{
      const sy = ((sp.y - p * sp.speedY * 2.5 + 1.0) % 1.0) * H;
      const sx = sp.x * W + Math.sin(p * Math.PI * 3 + sp.phase) * 18;
      const a = 0.25 + 0.65 * (0.5 + 0.5 * Math.sin(p * Math.PI * 5 + sp.phase));
      ctx.fillStyle = sp.gold
        ? `rgba(253, 224, 71, ${{a.toFixed(3)}})`
        : `rgba(125, 211, 252, ${{a.toFixed(3)}})`;
      ctx.beginPath();
      ctx.arc(sx, sy, sp.r, 0, Math.PI * 2);
      ctx.fill();
    }}

    ctx.restore();

    ctx.save();
    ctx.scale(CW / W, CH / H);
    // 8. Upper-middle clean readability veil (keeps top headline razor-sharp without hiding vault)
    const topVeil = ctx.createLinearGradient(0, 0, 0, H * 0.46);
    topVeil.addColorStop(0, "rgba(2, 6, 23, 0.72)");
    topVeil.addColorStop(0.55, "rgba(2, 6, 23, 0.36)");
    topVeil.addColorStop(1, "rgba(2, 6, 23, 0.0)");
    ctx.fillStyle = topVeil;
    ctx.fillRect(0, 0, W, H * 0.46);

    // Edge cinematic vignette
    const vig = ctx.createRadialGradient(cx, H * 0.5, W * 0.32, cx, H * 0.5, H * 0.76);
    vig.addColorStop(0, "rgba(2, 6, 23, 0)");
    vig.addColorStop(1, "rgba(2, 6, 23, 0.66)");
    ctx.fillStyle = vig;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }}

  window.__seek = function(sec) {{
    renderFrame(Math.max(0, Math.min(DUR, Number(sec) || 0)));
  }};
  window.__seek(0);
  window.__ready = true;
}})();
</script>
</body>
</html>
"""


class ProceduralHeroProvider(HeroBrollProvider):
    """Deterministic zero-API offline Hero B-Roll renderer (Chrome Canvas2D + FFmpeg fallback)."""

    name = "procedural"

    def __init__(self, *, use_ffmpeg_fallback: bool = False) -> None:
        self.use_ffmpeg_fallback = use_ffmpeg_fallback

    def is_configured(self) -> bool:
        return True

    def generate(self, req: HeroBrollRequest, out_mp4: Path) -> dict[str, Any]:
        dur = clamp_hero_duration(req.duration)
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        if not self.use_ffmpeg_fallback:
            try:
                from .three_actor import resolve_node_bin

                repo_root = Path(__file__).resolve().parent.parent
                renderer = repo_root / "three_robot" / "engine" / "render_hf_sky.mjs"
                html_path = out_mp4.with_suffix(".html")
                html_path.write_text(
                    build_procedural_hero_html(
                        width=req.width,
                        height=req.height,
                        duration=dur,
                        world_theme=req.world_theme,
                    ),
                    encoding="utf-8",
                )
                subprocess.run(
                    [
                        resolve_node_bin(),
                        str(renderer),
                        "--html", str(html_path),
                        "--out-mp4", str(out_mp4),
                        "--width", str(req.width),
                        "--height", str(req.height),
                        "--fps", str(req.fps),
                        "--duration", f"{dur:.3f}",
                    ],
                    check=True,
                )
                return {
                    "provider": self.name,
                    "backend": "chrome_canvas",
                    "html": str(html_path),
                    "video": str(out_mp4),
                }
            except Exception:
                pass

        # Pure FFmpeg deterministic atmospheric fallback (for minimal/sandbox test environments)
        ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
        pal = _PROCEDURAL_PALETTES.get(req.world_theme, _PROCEDURAL_PALETTES["quantum_vault"])
        base_hex = pal["bg1"].replace("#", "0x")
        subprocess.run(
            [
                ffmpeg, "-v", "error", "-y",
                "-f", "lavfi",
                "-i", f"color=c={base_hex}:s={req.width}x{req.height}:r={req.fps}:d={dur:.3f}",
                "-vf", "vignette=PI/4",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "veryfast",
                "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True,
        )
        return {"provider": self.name, "backend": "ffmpeg_fallback", "video": str(out_mp4)}


class BlenderPhysicsProvider(HeroBrollProvider):
    """Deterministic local Blender Cycles 3D physics Hero B-Roll renderer (zero API cost)."""

    name = "blender_physics"

    def __init__(self, *, blender_bin: str | None = None, samples: int | None = None) -> None:
        self.blender_bin = blender_bin
        self.samples = samples

    def is_configured(self) -> bool:
        from .blender_physics_broll import resolve_blender_bin

        return resolve_blender_bin(self.blender_bin) is not None

    def build_payload(self, req: HeroBrollRequest) -> dict[str, Any]:
        from .blender_physics_broll import DEFAULT_BLENDER_SAMPLES, infer_physics_scene

        scene_name = req.physics_scene or infer_physics_scene(req.prompt, req.world_theme)
        return {
            "provider": self.name,
            "scene": scene_name,
            "duration": clamp_hero_duration(req.duration),
            "width": int(req.width),
            "height": int(req.height),
            "fps": int(req.fps),
            "aspect_ratio": req.aspect_ratio,
            "world_theme": req.world_theme,
            "samples": int(req.samples or self.samples or DEFAULT_BLENDER_SAMPLES),
            "scene_params": dict(req.scene_params or {}),
        }

    def generate(self, req: HeroBrollRequest, out_mp4: Path) -> dict[str, Any]:
        from .blender_physics_broll import render_blender_physics_clip

        if not self.is_configured():
            raise RuntimeError("BlenderPhysicsProvider requires a local Blender installation")
        payload = self.build_payload(req)
        return render_blender_physics_clip(
            out_mp4,
            scene=payload["scene"],
            width=payload["width"],
            height=payload["height"],
            fps=payload["fps"],
            duration=payload["duration"],
            world_theme=payload["world_theme"],
            samples=payload["samples"],
            scene_params=payload["scene_params"],
            blender_bin=self.blender_bin,
        )


def get_hero_broll_provider(name: str, **kwargs: Any) -> HeroBrollProvider:
    """Instantiate a Hero B-Roll provider adapter by canonical name."""
    key = (name or "auto").strip().lower()
    if key == "veo3":
        return Veo3Provider(**kwargs)
    if key == "kling3":
        return Kling3Provider(**kwargs)
    if key == "seedance":
        return SeedanceProvider(**kwargs)
    if key == "wan_local":
        return WanLocalProvider(**kwargs)
    if key == "local_clip":
        return LocalClipProvider()
    if key == "blender_physics":
        return BlenderPhysicsProvider(**kwargs)
    if key == "procedural":
        return ProceduralHeroProvider(**kwargs)
    raise ValueError(f"Unknown Hero B-Roll provider: {name!r} (expected one of {HERO_BROLL_PROVIDERS})")


def resolve_hero_provider(
    preferred: str = "auto",
    *,
    local_path: str | None = None,
    strict_remote: bool = False,
) -> HeroBrollProvider:
    """Resolve the best available Hero B-Roll provider without crashing when API keys are absent."""
    if local_path and Path(local_path).is_file():
        return LocalClipProvider()
    pref = (preferred or "auto").strip().lower()
    if pref != "auto":
        prov = get_hero_broll_provider(pref)
        if prov.is_configured() or strict_remote:
            return prov
        return ProceduralHeroProvider()

    for candidate in ("veo3", "kling3", "seedance", "wan_local"):
        prov = get_hero_broll_provider(candidate)
        if prov.is_configured():
            return prov
    return ProceduralHeroProvider()


def build_hero_headline_html(
    headline: str,
    *,
    eyebrow: str = "",
    subtitle: str = "",
    width: int = 1080,
    height: int = 1920,
    duration: float = HERO_BROLL_DEFAULT_SECONDS,
    accent: str = "#fbbf24",
    lang: str = "zh",
) -> str:
    """Build a transparent, deterministic kinetic typography overlay to composite over text-free Hero B-Roll."""
    dur = clamp_hero_duration(duration)
    s = max(0.35, float(width) / 1080.0)
    pad_top = int(round(250 * s))
    pad_x = int(round(76 * s))
    eyebrow_fs = max(14, int(round(28 * s)))
    title_fs = max(36, int(round(86 * s)))
    sub_fs = max(18, int(round(38 * s)))
    rule_w = int(round(180 * s))
    rule_h = max(4, int(round(7 * s)))
    eyebrow_html = (
        f'<div class="hero-eyebrow" id="hero-eyebrow">{html_lib.escape(eyebrow)}</div>'
        if eyebrow.strip()
        else ""
    )
    sub_html = (
        f'<div class="hero-sub" id="hero-sub">{html_lib.escape(subtitle)}</div>'
        if subtitle.strip()
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="{html_lib.escape(lang)}">
<head>
<meta charset="UTF-8" />
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  html, body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: transparent;
    font-family: "PingFang SC", "Noto Sans SC", "Hiragino Sans GB", "Inter", -apple-system, sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .hero-wrap {{
    position: relative;
    width: {width}px;
    height: {height}px;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: {pad_top}px {pad_x}px 0 {pad_x}px;
    text-align: center;
  }}
  .hero-eyebrow {{
    display: inline-flex;
    align-items: center;
    gap: {int(round(10 * s))}px;
    padding: {int(round(12 * s))}px {int(round(26 * s))}px;
    border-radius: 999px;
    background: rgba(10, 18, 36, 0.76);
    border: 1.5px solid rgba(251, 191, 36, 0.68);
    color: {accent};
    font-size: {eyebrow_fs}px;
    font-weight: 800;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    box-shadow: 0 10px 28px rgba(2, 6, 23, 0.45);
    margin-bottom: {int(round(34 * s))}px;
  }}
  .hero-title {{
    font-size: {title_fs}px;
    font-weight: 900;
    line-height: 1.16;
    letter-spacing: -0.02em;
    color: #ffffff;
    text-shadow:
      0 10px 34px rgba(2, 6, 23, 0.92),
      0 2px 10px rgba(2, 6, 23, 0.85),
      0 0 42px rgba(56, 189, 248, 0.28);
    max-width: {int(round(920 * s))}px;
  }}
  .hero-rule {{
    width: {rule_w}px;
    height: {rule_h}px;
    border-radius: 999px;
    background: linear-gradient(90deg, #38bdf8 0%, {accent} 100%);
    margin: {int(round(32 * s))}px auto {int(round(28 * s))}px auto;
    box-shadow: 0 0 24px rgba(251, 191, 36, 0.65);
    transform-origin: center center;
  }}
  .hero-sub {{
    font-size: {sub_fs}px;
    font-weight: 700;
    line-height: 1.42;
    color: rgba(241, 245, 249, 0.96);
    text-shadow: 0 6px 24px rgba(2, 6, 23, 0.92);
    max-width: {int(round(860 * s))}px;
    padding: {int(round(14 * s))}px {int(round(28 * s))}px;
    border-radius: {int(round(16 * s))}px;
    background: rgba(8, 15, 32, 0.56);
    border: 1px solid rgba(148, 163, 184, 0.28);
  }}
</style>
</head>
<body>
  <div class="hero-wrap">
    {eyebrow_html}
    <h1 class="hero-title" id="hero-title">{html_lib.escape(headline)}</h1>
    <div class="hero-rule" id="hero-rule"></div>
    {sub_html}
  </div>
  <script src="/kit/gsap.min.js"></script>
  <script src="/kit/hf-motion-kit.js"></script>
  <script>
    (function() {{
      const DUR = {dur:.4f};
      const tl = gsap.timeline({{ paused: true }});
      if (document.querySelector("#hero-eyebrow")) {{
        HFKit.enterWithAnticipation(tl, "#hero-eyebrow", {{ y: -22, scale: 0.92, duration: 0.46 }}, 0.08);
      }}
      HFKit.enterWithAnticipation(tl, "#hero-title", {{ y: 38, scale: 0.92, duration: 0.56 }}, 0.16);
      tl.fromTo(
        "#hero-rule",
        {{ scaleX: 0, opacity: 0 }},
        {{ scaleX: 1, opacity: 1, duration: 0.48, ease: HFKit.PHYSICS.springSnappy }},
        0.44
      );
      if (document.querySelector("#hero-sub")) {{
        tl.fromTo(
          "#hero-sub",
          {{ opacity: 0, y: 20 }},
          {{ opacity: 1, y: 0, duration: 0.46, ease: HFKit.PHYSICS.springSilky }},
          0.56
        );
      }}
      window.__seek = function(sec) {{
        tl.time(Math.max(0, Math.min(DUR, Number(sec) || 0)), false);
      }};
      window.__seek(0);
      window.__ready = true;
    }})();
  </script>
</body>
</html>
"""


def render_hero_headline_overlay(
    headline: str,
    out_mov: Path,
    *,
    eyebrow: str = "",
    subtitle: str = "",
    width: int = 1080,
    height: int = 1920,
    duration: float = HERO_BROLL_DEFAULT_SECONDS,
    fps: int = 30,
    accent: str = "#fbbf24",
    lang: str = "zh",
) -> dict[str, Any]:
    """Render a transparent ARGB `.mov` deterministic kinetic headline overlay for a Hero B-Roll slot."""
    from .three_actor import resolve_node_bin

    dur = clamp_hero_duration(duration)
    out_mov = Path(out_mov)
    out_mov.parent.mkdir(parents=True, exist_ok=True)
    html_text = build_hero_headline_html(
        headline,
        eyebrow=eyebrow,
        subtitle=subtitle,
        width=width,
        height=height,
        duration=dur,
        accent=accent,
        lang=lang,
    )
    html_path = out_mov.with_suffix(".html")
    html_path.write_text(html_text, encoding="utf-8")

    repo_root = Path(__file__).resolve().parent.parent
    renderer = repo_root / "three_robot" / "engine" / "render_hf_sky.mjs"
    subprocess.run(
        [
            resolve_node_bin(),
            str(renderer),
            "--html", str(html_path),
            "--out-mov", str(out_mov),
            "--width", str(width),
            "--height", str(height),
            "--fps", str(fps),
            "--duration", f"{dur:.3f}",
        ],
        check=True,
    )
    return {"overlay": str(out_mov), "html": str(html_path), "duration": dur}


def prepare_hero_broll_slots(
    folder: Path,
    lang: str,
    hero_specs: list[dict[str, Any]] | dict[str, Any] | None,
    *,
    script_text: str = "",
    title: str = "",
    world_theme: str = "quantum_vault",
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    use_ffmpeg_fallback: bool = False,
) -> list[dict[str, Any]]:
    """Prepare up to 2 cached 4-second GenAI Hero B-Roll slots for an episode.

    Each returned slot contains:
    - `slot`, `shot_id`, `start`, `end`, `duration` (clamped 2.5–5.0s)
    - `editorial_asset` (path to text-free MP4)
    - `editorial_overlay` (optional transparent `.mov` deterministic kinetic headline)
    - `transition_out` (default `"zoom_out"`), `transition_dur` (default `0.45`)
    - `provider`, `prompt`, `cached`
    """
    if not hero_specs:
        return []
    raw_list = [hero_specs] if isinstance(hero_specs, dict) else list(hero_specs)
    # Enforce 2026 golden rule: at most 2 Hero B-Roll slots per episode
    raw_list = raw_list[:HERO_BROLL_MAX_SLOTS]

    hero_dir = Path(folder) / "robot2" / "broll" / "hero" / lang
    hero_dir.mkdir(parents=True, exist_ok=True)
    prepared: list[dict[str, Any]] = []

    for idx, raw in enumerate(raw_list):
        spec = dict(raw or {})
        slot_name = str(spec.get("slot") or ("opening_hook" if idx == 0 else "climax_hero"))
        dur = clamp_hero_duration(spec.get("duration", HERO_BROLL_DEFAULT_SECONDS))
        start = float(spec.get("start", 0.0))
        end = round(start + dur, 3)

        prompt_bundle = build_hero_broll_prompt(
            script_text=script_text,
            title=title,
            world_theme=str(spec.get("world_theme") or world_theme),
            slot=slot_name,
            duration=dur,
            aspect_ratio="9:16" if height >= width else "16:9",
            custom_prompt=spec.get("prompt"),
        )

        local_clip = spec.get("local_clip") or spec.get("path")
        if local_clip and not Path(str(local_clip)).is_absolute():
            cand = Path(folder) / str(local_clip)
            local_clip = str(cand) if cand.is_file() else str(local_clip)

        physics_scene = spec.get("physics_scene")
        scene_params = dict(spec.get("scene_params") or {})
        samples = spec.get("samples")

        preferred_provider = str(spec.get("provider") or ("blender_physics" if physics_scene else "auto"))
        provider = resolve_hero_provider(
            preferred_provider,
            local_path=str(local_clip) if local_clip else None,
        )
        if isinstance(provider, ProceduralHeroProvider) and use_ffmpeg_fallback:
            provider = ProceduralHeroProvider(use_ffmpeg_fallback=True)

        cache_payload: dict[str, Any] = {
            "provider": provider.name,
            "prompt": prompt_bundle["prompt"],
            "duration": dur,
            "size": f"{width}x{height}@{fps}",
            "local": str(local_clip or ""),
            "world_theme": prompt_bundle["world_theme"],
        }
        if provider.name == "blender_physics" or physics_scene:
            cache_payload["physics_scene"] = str(physics_scene or "")
            cache_payload["scene_params"] = scene_params
            cache_payload["samples"] = samples

        cache_key = hashlib.sha256(
            json.dumps(
                cache_payload,
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()[:14]

        out_mp4 = hero_dir / f"{slot_name}_{provider.name}_{cache_key}.mp4"
        cached = out_mp4.is_file() and out_mp4.stat().st_size > 1024
        gen_meta: dict[str, Any] = {"provider": provider.name, "video": str(out_mp4)}
        if not cached:
            req = HeroBrollRequest(
                prompt=prompt_bundle["prompt"],
                negative_prompt=prompt_bundle["negative_prompt"],
                duration=dur,
                width=width,
                height=height,
                fps=fps,
                aspect_ratio=prompt_bundle["aspect_ratio"],
                world_theme=prompt_bundle["world_theme"],
                slot=slot_name,
                local_path=str(local_clip) if local_clip else None,
                seed=spec.get("seed"),
                physics_scene=str(physics_scene) if physics_scene else None,
                scene_params=scene_params or None,
                samples=int(samples) if samples is not None else None,
            )
            gen_meta = provider.generate(req, out_mp4)

        overlay_path: str | None = None
        headline = str((spec.get("headline_en") if lang == "en" else None) or spec.get("headline") or "").strip()
        eyebrow = str((spec.get("eyebrow_en") if lang == "en" else None) or spec.get("eyebrow") or "")
        subtitle = str((spec.get("subtitle_en") if lang == "en" else None) or spec.get("subtitle") or "")
        if headline and not use_ffmpeg_fallback:
            ov_hash = hashlib.sha256(
                f"{lang}|{headline}|{eyebrow}|{subtitle}|{dur}|{width}x{height}".encode("utf-8")
            ).hexdigest()[:12]
            ov_mov = hero_dir / f"{slot_name}_headline_{ov_hash}.mov"
            if not (ov_mov.is_file() and ov_mov.stat().st_size > 1024):
                render_hero_headline_overlay(
                    headline,
                    ov_mov,
                    eyebrow=eyebrow,
                    subtitle=subtitle,
                    width=width,
                    height=height,
                    duration=dur,
                    fps=fps,
                    lang=lang,
                )
            overlay_path = str(ov_mov)

        entry: dict[str, Any] = {
            "slot": slot_name,
            "shot_id": int(spec.get("shot_id", 1 if idx == 0 else 4)),
            "start": start,
            "end": end,
            "duration": dur,
            "provider": provider.name,
            "prompt": prompt_bundle["prompt"],
            "world_theme": prompt_bundle["world_theme"],
            "editorial_asset": str(out_mp4),
            "editorial_overlay": overlay_path,
            "pip_mode": str(spec.get("pip_mode") or "hidden"),
            "transition_out": str(spec.get("transition_out") or "zoom_out"),
            "transition_dur": float(spec.get("transition_dur", 0.45)),
            "cached": cached,
            "meta": gen_meta,
        }
        prepared.append(entry)

    (hero_dir / "hero_manifest.json").write_text(
        json.dumps(prepared, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return prepared
