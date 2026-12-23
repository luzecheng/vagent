"""Look-dev lighting reference workflow for new Animation Studio scenes & episodes.

Workflow:
1. Generate or register a mood reference still (`build/lookdev/mood_ref.png`) — strictly
   as a lighting/color-temperature/DOF reference, NEVER loaded or warped as a 3D texture.
2. Extract physically grounded Blender lighting + DOF parameters (`lighting_spec.json`):
   key/fill/rim azimuth & elevation, Kelvin color temperatures (converted to linear RGB),
   world skylight strength, camera f-stop / focus distance, and AgX exposure.
3. Optionally render a Blender look-dev test frame side-by-side with `mood_ref.png`
   (`build/lookdev/compare.jpg`) and iteratively refine light direction, color temperature,
   and DOF until the 3D render matches the reference mood.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
from typing import Any
import urllib.error
import urllib.request


SCHEMA_VERSION = "vagent-lookdev-v1"
USAGE_GUARD = "lighting_reference_only_never_texture"
LOOKDEV_REL = Path("build/lookdev")
SPEC_NAME = "lighting_spec.json"
REF_NAME = "mood_ref.png"
COMPARE_NAME = "compare.jpg"
RENDER_NAME = "blender_render.jpg"


class LookDevError(RuntimeError):
    """Recoverable error in look-dev reference generation, analysis, or Blender test render."""


def kelvin_to_linear_rgb(kelvin: float) -> list[float]:
    """Convert blackbody color temperature (1800K–12000K) to Blender linear RGB [0..1]."""
    k = max(1800.0, min(12000.0, float(kelvin))) / 100.0
    if k <= 66.0:
        r = 255.0
        g = max(0.0, min(255.0, 99.4708025861 * math.log(k) - 161.1195681661))
        b = 0.0 if k <= 19.0 else max(0.0, min(255.0, 138.5177312231 * math.log(k - 10.0) - 305.0447927307))
    else:
        r = max(0.0, min(255.0, 329.698727446 * ((k - 60.0) ** -0.1332047592)))
        g = max(0.0, min(255.0, 288.1221695283 * ((k - 60.0) ** -0.0755148492)))
        b = 255.0
    # sRGB -> linear
    out = []
    for c in (r / 255.0, g / 255.0, b / 255.0):
        lin = c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        out.append(round(max(0.0, min(1.0, lin)), 4))
    return out


def _clamp(val: Any, lo: float, hi: float, default: float) -> float:
    try:
        v = float(val)
        if not math.isfinite(v):
            return default
        return round(max(lo, min(hi, v)), 3)
    except (TypeError, ValueError):
        return default


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_json(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    if not text:
        return None
    cands = [text]
    if "```" in text:
        for block in text.split("```")[1::2]:
            cands.append(block.removeprefix("json").strip())
    dec = json.JSONDecoder()
    for c in cands:
        try:
            obj = json.loads(c)
            if isinstance(obj, dict):
                if isinstance(obj.get("result"), str):
                    inner = _extract_json(obj["result"])
                    if inner is not None:
                        return inner
                return obj
        except json.JSONDecodeError:
            pass
        for idx, ch in enumerate(c):
            if ch != "{":
                continue
            try:
                obj, _ = dec.raw_decode(c[idx:])
                if isinstance(obj, dict):
                    if isinstance(obj.get("result"), str):
                        inner = _extract_json(obj["result"])
                        if inner is not None:
                            return inner
                    return obj
            except json.JSONDecodeError:
                continue
    return None


def _norm_light(raw: dict[str, Any] | None, *, defaults: dict[str, float]) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    kelvin = _clamp(raw.get("kelvin"), 1800.0, 12000.0, defaults["kelvin"])
    rgb = raw.get("rgb_linear")
    if isinstance(rgb, (list, tuple)) and len(rgb) == 3:
        rgb_clean = [_clamp(c, 0.0, 1.0, 0.8) for c in rgb]
    else:
        rgb_clean = kelvin_to_linear_rgb(kelvin)
    return {
        "azimuth_deg": _clamp(raw.get("azimuth_deg"), -180.0, 180.0, defaults["azimuth_deg"]),
        "elevation_deg": _clamp(raw.get("elevation_deg"), 5.0, 85.0, defaults["elevation_deg"]),
        "distance": _clamp(raw.get("distance"), 1.5, 16.0, defaults.get("distance", 4.5)),
        "kelvin": int(round(kelvin)),
        "rgb_linear": rgb_clean,
        "energy": _clamp(raw.get("energy"), 10.0, 3000.0, defaults["energy"]),
        "size": _clamp(raw.get("size"), 0.2, 10.0, defaults["size"]),
    }


def normalize_lighting_spec(
    raw: dict[str, Any],
    *,
    ref_path: Path,
    project: Path,
    mood_prompt: str,
    provider: str,
    activated: bool = False,
) -> dict[str, Any]:
    """Validate and clamp a lighting & DOF spec into Blender-safe bounds."""
    if not isinstance(raw, dict):
        raise LookDevError("灯光规格必须是 JSON 对象")
    key_l = _norm_light(
        raw.get("key_light"),
        defaults={"azimuth_deg": -35.0, "elevation_deg": 42.0, "kelvin": 3800.0, "energy": 300.0, "size": 2.4},
    )
    fill_l = _norm_light(
        raw.get("fill_light"),
        defaults={"azimuth_deg": 125.0, "elevation_deg": 24.0, "kelvin": 7200.0, "energy": 110.0, "size": 3.2},
    )
    rim_l = _norm_light(
        raw.get("rim_light"),
        defaults={"azimuth_deg": 155.0, "elevation_deg": 36.0, "kelvin": 3200.0, "energy": 240.0, "size": 1.8},
    )
    w_raw = raw.get("world") if isinstance(raw.get("world"), dict) else {}
    w_kelvin = int(round(_clamp(w_raw.get("kelvin"), 2200.0, 12000.0, 7600.0)))
    w_rgb = w_raw.get("rgb_linear")
    world = {
        "kelvin": w_kelvin,
        "rgb_linear": (
            [_clamp(c, 0.0, 1.0, 0.75) for c in w_rgb]
            if isinstance(w_rgb, (list, tuple)) and len(w_rgb) == 3
            else kelvin_to_linear_rgb(w_kelvin)
        ),
        "strength": _clamp(w_raw.get("strength"), 0.05, 3.0, 0.48),
    }
    dof_raw = raw.get("camera_dof") if isinstance(raw.get("camera_dof"), dict) else {}
    camera_dof = {
        "use_dof": bool(dof_raw.get("use_dof", True)),
        "aperture_fstop": _clamp(dof_raw.get("aperture_fstop"), 1.2, 16.0, 2.2),
        "aperture_blades": int(_clamp(dof_raw.get("aperture_blades"), 5, 12, 8)),
        "focus_distance": _clamp(dof_raw.get("focus_distance"), 0.5, 50.0, 5.2),
        "lens_mm": _clamp(dof_raw.get("lens_mm"), 18.0, 135.0, 50.0),
    }
    cm_raw = raw.get("color_management") if isinstance(raw.get("color_management"), dict) else {}
    color_management = {
        "exposure": _clamp(cm_raw.get("exposure"), -2.5, 2.0, -0.2),
        "look": str(cm_raw.get("look") or "AgX - Medium High Contrast"),
    }
    rel_ref = ref_path.relative_to(project).as_posix() if ref_path.is_relative_to(project) else str(ref_path)
    return {
        "schema_version": SCHEMA_VERSION,
        "usage": USAGE_GUARD,
        "activated": bool(activated),
        "mood_prompt": mood_prompt,
        "reference_image": rel_ref,
        "reference_sha256": _sha256(ref_path) if ref_path.is_file() else "",
        "provider": provider,
        "key_light": key_l,
        "fill_light": fill_l,
        "rim_light": rim_l,
        "world": world,
        "camera_dof": camera_dof,
        "color_management": color_management,
        "lighting_notes": str(raw.get("lighting_notes") or "").strip(),
    }


def load_active_lookdev(project: Path) -> dict[str, Any] | None:
    """Return the activated lighting_spec.json for a project, or None if absent/inactive."""
    spec_path = Path(project) / LOOKDEV_REL / SPEC_NAME
    if not spec_path.is_file():
        return None
    try:
        data = json.loads(spec_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if isinstance(data, dict) and data.get("activated") is True and data.get("usage") == USAGE_GUARD:
        return data
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Step 1: Generate Mood Reference Still (NEVER used as a texture)
# ─────────────────────────────────────────────────────────────────────────────

def _mood_image_prompt(mood: str, *, aspect: str = "16:9") -> str:
    return (
        f"Cinematic 3D animated film lighting & atmosphere look-dev reference still ({aspect}). "
        f"Mood: {mood}. "
        "Focus strictly on clear key light direction, warm/cool color temperature contrast, soft rim separation, "
        "natural volumetric atmosphere, and optical depth of field bokeh. "
        "No text, no captions, no watermark, no split-screen collage."
    )


def generate_mood_reference(
    mood: str,
    dest: Path,
    *,
    provider: str = "auto",
    aspect: str = "16:9",
    timeout: int = 180,
) -> tuple[Path, str]:
    """Generate a single mood/lighting reference still into `dest`."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    prompt = _mood_image_prompt(mood, aspect=aspect)
    spec = (provider or "auto").strip().lower()

    if spec in {"auto", "gemini"} and (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        model = os.environ.get("VAGENT_IMAGE_MODEL") or "gemini-2.5-flash-image"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for cand in data.get("candidates") or []:
                for part in (cand.get("content") or {}).get("parts") or []:
                    inline = part.get("inlineData") or part.get("inline_data")
                    if isinstance(inline, dict) and inline.get("data"):
                        dest.write_bytes(base64.b64decode(inline["data"]))
                        return dest, "gemini"
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            if spec == "gemini":
                raise LookDevError(f"Gemini 生成氛围参考图失败: {exc}") from exc

    if spec in {"auto", "openai"} and os.environ.get("OPENAI_API_KEY"):
        api_key = os.environ["OPENAI_API_KEY"]
        base_url = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        model = os.environ.get("VAGENT_IMAGE_MODEL") or "gpt-image-1"
        size = "1536x1024" if aspect == "16:9" else "1024x1536"
        payload = {"model": model, "prompt": prompt, "size": size}
        req = urllib.request.Request(
            f"{base_url}/images/generations",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            b64 = (data.get("data") or [{}])[0].get("b64_json")
            if b64:
                dest.write_bytes(base64.b64decode(b64))
                return dest, "openai"
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            if spec == "openai":
                raise LookDevError(f"OpenAI 生成氛围参考图失败: {exc}") from exc

    if spec in {"auto", "agy"} and shutil.which("agy"):
        agy_prompt = (
            f"请调用 image-generator 生成一张仅用于 Blender 灯光/色温/景深参考的氛围图（{aspect}），"
            f"画面氛围要求：{mood}（不要文字、不要水印、不要拼图）。"
            f"生成后请将图片原样复制到 `{dest.resolve()}`，只回复保存路径。"
        )
        cmd = [
            "agy",
            "--prompt",
            agy_prompt,
            "--mode",
            "accept-edits",
            "--add-dir",
            str(dest.parent.resolve()),
            "--print-timeout",
            f"{timeout}s",
        ]
        done = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, text=True, timeout=timeout + 15, check=False)
        if done.returncode == 0 and dest.is_file() and dest.stat().st_size > 0:
            return dest, "agy"
        if spec == "agy":
            raise LookDevError(f"agy 生成氛围参考图失败: {(done.stderr or done.stdout).strip()[-600:]}")

    raise LookDevError(
        "无法自动生成氛围参考图（未配置 GEMINI_API_KEY / OPENAI_API_KEY 或本机 agy 不可用）。"
        "请先用 image-generator 生成一张氛围图，再用 `--ref <图片路径>` 传入。"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Step 2: Analyze Reference Image -> Blender Lighting & DOF Spec
# ─────────────────────────────────────────────────────────────────────────────

def _analysis_prompt(mood: str, *, compare_mode: bool = False, current_spec: dict[str, Any] | None = None) -> str:
    extra = ""
    if compare_mode and current_spec is not None:
        extra = (
            "\n当前有两张图：第 1 张是目标氛围参考图（mood_ref），第 2 张是 Blender 实际渲染图（blender_render）。\n"
            f"当前 Blender 灯光参数为：\n{json.dumps(current_spec, ensure_ascii=False, indent=2)}\n"
            "请严格对比两张图的【主光方向、暖冷色温、暗部填充、轮廓光强度、背景光强度、景深虚化程度、整体曝光】，"
            "直接给出修正后的完整 JSON 参数，让 Blender 渲染更贴近第 1 张氛围参考图。\n"
        )
    return f"""你是 3D 电影灯光指导（Look-Dev Director）。氛围目标：{mood or '以参考图为准'}。
绝不要把参考图当贴图使用——你只负责把参考图的【光向、色温、景深、曝光】转译为 Blender Cycles 物理布光参数。
{extra}
坐标系约定：相机位于 -Y 看向 +Y 目标点；azimuth_deg = 0 为正面顺光，-90 为画面左侧光，+90 为画面右侧光，±150~180 为逆光/轮廓光；elevation_deg ∈ [5, 85] 为仰角。

只返回一个严格 JSON 对象（不要 Markdown 代码块外多余说明）：
{{
  "key_light": {{"azimuth_deg": -35, "elevation_deg": 40, "distance": 4.5, "kelvin": 3600, "energy": 320, "size": 2.4}},
  "fill_light": {{"azimuth_deg": 125, "elevation_deg": 24, "distance": 4.8, "kelvin": 7200, "energy": 110, "size": 3.2}},
  "rim_light": {{"azimuth_deg": 155, "elevation_deg": 36, "distance": 4.2, "kelvin": 3200, "energy": 260, "size": 1.8}},
  "world": {{"kelvin": 7800, "strength": 0.45}},
  "camera_dof": {{"use_dof": true, "aperture_fstop": 2.0, "aperture_blades": 8, "focus_distance": 5.2, "lens_mm": 50}},
  "color_management": {{"exposure": -0.2, "look": "AgX - Medium High Contrast"}},
  "lighting_notes": "一句话总结主光方向、冷暖对比和景深层次"
}}"""


def _pixel_fallback_spec(ref_path: Path) -> dict[str, Any]:
    """Deterministic offline pixel analysis of key light direction, color temperature, and DOF."""
    from PIL import Image, ImageFilter, ImageStat

    img = Image.open(ref_path).convert("RGB").resize((256, 144))
    w, h = img.size
    left = ImageStat.Stat(img.crop((0, 0, w // 2, h)).convert("L")).mean[0]
    right = ImageStat.Stat(img.crop((w // 2, 0, w, h)).convert("L")).mean[0]
    top = ImageStat.Stat(img.crop((0, 0, w, h // 2)).convert("L")).mean[0]
    bottom = ImageStat.Stat(img.crop((0, h // 2, w, h)).convert("L")).mean[0]
    r_m, g_m, b_m = ImageStat.Stat(img).mean
    mean_lum = ImageStat.Stat(img.convert("L")).mean[0]

    # Key azimuth from left/right luminance imbalance
    lr_diff = (right - left) / max(1.0, right + left)
    azimuth = max(-75.0, min(75.0, lr_diff * 180.0))
    tb_diff = (top - bottom) / max(1.0, top + bottom)
    elevation = max(18.0, min(68.0, 38.0 + tb_diff * 60.0))

    # Color temperature estimate from R/B warmth ratio
    warm_ratio = (r_m + 1.0) / (b_m + 1.0)
    key_kelvin = max(2600, min(7500, int(round(5600 / max(0.65, min(1.85, warm_ratio))))))
    fill_kelvin = 7600 if key_kelvin < 5200 else 4400

    # Rough shallow-DOF estimate comparing center edge energy vs outer border edge energy
    edges = img.convert("L").filter(ImageFilter.FIND_EDGES)
    center_e = ImageStat.Stat(edges.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4))).mean[0]
    outer_e = ImageStat.Stat(edges.crop((0, 0, w, h // 5))).mean[0]
    shallow = center_e > outer_e * 1.25
    fstop = 1.8 if shallow else 4.0
    exposure = round(max(-1.0, min(0.8, (mean_lum - 118.0) / 140.0)), 2)

    return {
        "key_light": {"azimuth_deg": round(azimuth, 1), "elevation_deg": round(elevation, 1), "kelvin": key_kelvin, "energy": 320, "size": 2.4},
        "fill_light": {"azimuth_deg": round(-azimuth + (90 if azimuth <= 0 else -90), 1), "elevation_deg": 24.0, "kelvin": fill_kelvin, "energy": 110, "size": 3.2},
        "rim_light": {"azimuth_deg": 155.0 if azimuth <= 0 else -155.0, "elevation_deg": 38.0, "kelvin": min(key_kelvin, 4200), "energy": 250, "size": 1.8},
        "world": {"kelvin": fill_kelvin, "strength": round(max(0.2, min(0.9, mean_lum / 220.0)), 2)},
        "camera_dof": {"use_dof": True, "aperture_fstop": fstop, "aperture_blades": 8, "focus_distance": 5.2, "lens_mm": 50},
        "color_management": {"exposure": exposure, "look": "AgX - Medium High Contrast"},
        "lighting_notes": f"Offline pixel estimate: key az={azimuth:.0f}° el={elevation:.0f}°, {key_kelvin}K vs {fill_kelvin}K fill, f/{fstop}.",
    }


def analyze_mood_reference(
    ref_path: Path,
    *,
    mood: str = "",
    provider: str = "auto",
    model: str | None = None,
    spec_json: Path | None = None,
    compare_render: Path | None = None,
    current_spec: dict[str, Any] | None = None,
    timeout: int = 120,
) -> tuple[dict[str, Any], str]:
    """Extract (or refine) Blender lighting + DOF spec from `ref_path` (and optional `compare_render`)."""
    if spec_json and Path(spec_json).is_file():
        return json.loads(Path(spec_json).read_text(encoding="utf-8")), "json"

    spec = (provider or "auto").strip().lower()
    images = [ref_path] + ([compare_render] if compare_render and compare_render.is_file() else [])
    prompt = _analysis_prompt(mood, compare_mode=len(images) == 2, current_spec=current_spec)

    if spec in {"auto", "gemini"} and (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        g_model = model or os.environ.get("VAGENT_VLM_MODEL") or "gemini-2.5-flash"
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for img_p in images:
            mime = "image/jpeg" if img_p.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
            parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(img_p.read_bytes()).decode("ascii")}})
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{g_model}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps({"contents": [{"parts": parts}], "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"}}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            parsed = _extract_json(txt)
            if parsed:
                return parsed, "gemini"
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, IndexError):
            if spec == "gemini":
                raise LookDevError("Gemini 分析氛围图失败")

    if spec in {"auto", "openai"} and os.environ.get("OPENAI_API_KEY"):
        api_key = os.environ["OPENAI_API_KEY"]
        base_url = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        o_model = model or os.environ.get("VAGENT_VLM_MODEL") or "gpt-4o-mini"
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for img_p in images:
            mime = "image/jpeg" if img_p.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(img_p.read_bytes()).decode('ascii')}", "detail": "high"}})
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps({"model": o_model, "temperature": 0.1, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": content}]}).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = str(data.get("choices", [{}])[0].get("message", {}).get("content", ""))
            parsed = _extract_json(txt)
            if parsed:
                return parsed, "openai"
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, IndexError):
            if spec == "openai":
                raise LookDevError("OpenAI 分析氛围图失败")

    if spec in {"auto", "agy"} and shutil.which("agy"):
        img_list = "、".join(f"`{p.resolve()}`" for p in images)
        agy_prompt = f"请先使用 read_file 查看图片 {img_list}（不要修改任何文件）。\n{prompt}"
        cmd = [
            "agy",
            "--prompt",
            agy_prompt,
            "--output-format",
            "json",
            "--mode",
            "plan",
            "--add-dir",
            str(ref_path.parent.resolve()),
            "--print-timeout",
            f"{timeout}s",
        ]
        if model:
            cmd += ["--model", model]
        done = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, text=True, timeout=timeout + 15, check=False)
        if done.returncode == 0:
            parsed = _extract_json(done.stdout)
            if parsed:
                return parsed, "agy"
        if spec == "agy":
            raise LookDevError(f"agy 分析氛围图失败: {(done.stderr or done.stdout).strip()[-600:]}")

    return _pixel_fallback_spec(ref_path), "pixel_fallback"


# ─────────────────────────────────────────────────────────────────────────────
# Step 3: Blender Look-Dev Test Render + Side-by-Side Comparison
# ─────────────────────────────────────────────────────────────────────────────

_BLENDER_LOOKDEV_SCRIPT = r"""
import json, sys
from pathlib import Path
import bpy

job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_bytes())
sys.path.insert(0, job["anim_dir"])
from series_blender import apply_lookdev, configure, install_stage

scene = bpy.context.scene
profile = job["profile"]
configure(scene, profile, preview=True)
scene.cycles.samples = int(job.get("samples", 4))
if job.get("build_demo_stage"):
    bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, 0))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.55, location=(0, 0, 0.55))
    bpy.ops.mesh.primitive_cylinder_add(radius=0.25, depth=1.1, location=(-1.1, 0.6, 0.55))
    bpy.ops.mesh.primitive_ico_sphere_add(radius=0.35, location=(1.1, 0.8, 0.35))
install_stage(scene, profile)
apply_lookdev(scene, job["spec"])
scene.frame_set(int(job.get("frame", 1)))
scene.render.filepath = job["out"]
scene.render.use_file_extension = True
if job.get("write_blend") and job.get("blend_path"):
    bpy.ops.wm.save_as_mainfile(filepath=job["blend_path"])
bpy.ops.render.render(write_still=True)
"""


def render_lookdev_compare(
    project: Path,
    spec: dict[str, Any],
    *,
    frame: int = 1,
    samples: int = 4,
    write_blend: bool = False,
) -> tuple[Path, Path]:
    """Render a quick Blender Cycles still with `spec` and stitch side-by-side with `mood_ref.png`."""
    blender = shutil.which("blender")
    if not blender:
        raise LookDevError("未找到 Blender，无法渲染布光对照图")
    from PIL import Image, ImageDraw
    from .series import profile as series_profile, read as read_board

    project = Path(project).resolve()
    look_dir = project / LOOKDEV_REL
    look_dir.mkdir(parents=True, exist_ok=True)
    ref_path = project / spec["reference_image"]
    out_jpg = look_dir / RENDER_NAME
    compare_jpg = look_dir / COMPARE_NAME

    board_path = project / "cinema.json" if (project / "cinema.json").is_file() else project / "animation.json"
    prof = series_profile("curly")
    if board_path.is_file():
        b = read_board(board_path)
        if b.get("series") == "荒野之心":
            prof = series_profile("wildheart")

    blend_path = project / "scene.blend"
    has_blend = blend_path.is_file()
    if write_blend and has_blend:
        bak = blend_path.with_suffix(".blend.pre_lookdev.bak")
        if not bak.is_file():
            shutil.copy2(blend_path, bak)

    with tempfile.TemporaryDirectory(prefix="vagent-lookdev-") as td:
        worker = Path(td) / "lookdev_worker.py"
        job_file = Path(td) / "job.json"
        worker.write_text(_BLENDER_LOOKDEV_SCRIPT, encoding="utf-8")
        job_file.write_text(
            json.dumps(
                {
                    "anim_dir": str(Path(__file__).resolve().parent),
                    "profile": prof,
                    "spec": spec,
                    "frame": frame,
                    "samples": samples,
                    "out": str(out_jpg.with_suffix("")),
                    "build_demo_stage": not has_blend,
                    "write_blend": bool(write_blend and has_blend),
                    "blend_path": str(blend_path) if has_blend else "",
                }
            ),
            encoding="utf-8",
        )
        cmd = [blender, "-b"]
        if has_blend:
            cmd.append(str(blend_path))
        else:
            cmd.append("--factory-startup")
        cmd += ["--python-exit-code", "3", "-P", str(worker), "--", str(job_file)]
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)
        if done.returncode != 0 or not out_jpg.is_file():
            raise LookDevError(f"Blender 布光对照渲染失败:\n{(done.stderr or done.stdout)[-1000:]}")

    # Stitch side-by-side comparison sheet: Left = Mood Reference, Right = Blender Actual Lighting
    left = Image.open(ref_path).convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)
    right = Image.open(out_jpg).convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (1280, 412), (18, 20, 26))
    canvas.paste(left, (0, 0))
    canvas.paste(right, (640, 0))
    draw = ImageDraw.Draw(canvas)
    kl, fl, rl = spec["key_light"], spec["fill_light"], spec["rim_light"]
    dof = spec["camera_dof"]
    footer = (
        f"LEFT: Mood Ref (NEVER texture)  |  RIGHT: Blender Cycles  |  "
        f"Key az={kl['azimuth_deg']} el={kl['elevation_deg']} {kl['kelvin']}K E={kl['energy']}  |  "
        f"Fill {fl['kelvin']}K  |  Rim {rl['kelvin']}K  |  DOF f/{dof['aperture_fstop']}  |  "
        f"Exp {spec['color_management']['exposure']}"
    )
    draw.text((14, 376), footer, fill=(232, 236, 244))
    canvas.save(compare_jpg, quality=92)
    return out_jpg, compare_jpg


def run_lookdev(
    project: Path,
    *,
    mood: str = "",
    ref: Path | None = None,
    image_provider: str = "auto",
    analyze_provider: str = "auto",
    model: str | None = None,
    spec_json: Path | None = None,
    render_compare: bool = False,
    rounds: int = 1,
    frame: int = 1,
    samples: int = 4,
    activate: bool = False,
    write_blend: bool = False,
) -> dict[str, Any]:
    """Run the full look-dev step: mood reference -> Blender lighting spec -> optional compare & refine."""
    project = Path(project).resolve()
    if not project.is_dir():
        raise LookDevError(f"工程目录不存在: {project}")
    look_dir = project / LOOKDEV_REL
    look_dir.mkdir(parents=True, exist_ok=True)
    ref_dest = look_dir / REF_NAME
    spec_dest = look_dir / SPEC_NAME

    ref_source = "existing"
    if ref is not None:
        src = Path(ref).expanduser().resolve()
        if not src.is_file():
            raise LookDevError(f"参考图不存在: {src}")
        if src != ref_dest:
            shutil.copy2(src, ref_dest)
        ref_source = "user_ref"
    elif not ref_dest.is_file():
        if not mood.strip():
            raise LookDevError("请提供 `--mood \"氛围描述\"` 或 `--ref <已有氛围图路径>`")
        _, ref_source = generate_mood_reference(mood.strip(), ref_dest, provider=image_provider)

    raw_spec, used_provider = analyze_mood_reference(
        ref_dest,
        mood=mood.strip(),
        provider=analyze_provider,
        model=model,
        spec_json=spec_json,
    )
    spec = normalize_lighting_spec(
        raw_spec,
        ref_path=ref_dest,
        project=project,
        mood_prompt=mood.strip(),
        provider=used_provider,
        activated=activate,
    )
    spec_dest.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    render_path: Path | None = None
    compare_path: Path | None = None
    if render_compare:
        for idx in range(max(1, rounds)):
            is_last = idx == max(1, rounds) - 1
            render_path, compare_path = render_lookdev_compare(
                project,
                spec,
                frame=frame,
                samples=samples,
                write_blend=(write_blend and is_last),
            )
            if not is_last and spec_json is None:
                refined_raw, used_provider = analyze_mood_reference(
                    ref_dest,
                    mood=mood.strip(),
                    provider=analyze_provider,
                    model=model,
                    compare_render=render_path,
                    current_spec=spec,
                )
                spec = normalize_lighting_spec(
                    refined_raw,
                    ref_path=ref_dest,
                    project=project,
                    mood_prompt=mood.strip(),
                    provider=used_provider,
                    activated=activate,
                )
                spec_dest.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "project": str(project),
        "reference_image": str(ref_dest),
        "reference_source": ref_source,
        "spec_path": str(spec_dest),
        "provider": used_provider,
        "activated": spec["activated"],
        "render_path": str(render_path) if render_path else None,
        "compare_path": str(compare_path) if compare_path else None,
        "spec": spec,
    }
