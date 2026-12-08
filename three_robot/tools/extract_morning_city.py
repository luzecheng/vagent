"""Extract crisp, high-clarity MORNING architectural PBR facades & straightened Shenzhen Bay skyline.

Outputs under three_robot/assets/rainy_city/photo_pbr_morning/:
  - facade_morning_01..04_{albedo,roughness,bump}.jpg  (full-clarity daylight/dawn glass facades, zero night crush)
  - skyline_shenzhen_morning.png                       (perspective-straightened crisp morning Spring Bamboo RGBA)
  - manifest.json
"""
from __future__ import annotations

import collections
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

REPO = Path("/Users/luzhongliang/vagent")
OUT_DIR = REPO / "three_robot" / "assets" / "rainy_city" / "photo_pbr_morning"
SRC_DIR = Path("/Users/luzhongliang/.gemini/antigravity-cli/brain/b73c95e0-b051-46b4-9776-cb41620cae8d/scratch/user_photos")


def _find_perspective_coeffs(dst_pts: list[tuple[float, float]], src_pts: list[tuple[float, float]]) -> list[float]:
    matrix, rhs = [], []
    for (x, y), (X, Y) in zip(dst_pts, src_pts):
        matrix.append([x, y, 1, 0, 0, 0, -X * x, -X * y])
        rhs.append(X)
        matrix.append([0, 0, 0, x, y, 1, -Y * x, -Y * y])
        rhs.append(Y)
    return np.linalg.solve(np.asarray(matrix, dtype=np.float64), np.asarray(rhs, dtype=np.float64)).tolist()


def rectify_quad(im: Image.Image, quad_norm: list[tuple[float, float]], out_size: tuple[int, int]) -> Image.Image:
    w, h = im.size
    ow, oh = out_size
    src_pts = [(qx * w, qy * h) for qx, qy in quad_norm]
    dst_pts = [(0.0, 0.0), (float(ow), 0.0), (float(ow), float(oh)), (0.0, float(oh))]
    coeffs = _find_perspective_coeffs(dst_pts, src_pts)
    return im.transform(out_size, Image.Transform.PERSPECTIVE, coeffs, resample=Image.Resampling.BICUBIC)


def build_morning_pbr(rect_im: Image.Image) -> dict[str, Image.Image]:
    """Preserve crisp high-definition architectural clarity for morning sunlight (zero dark night crushing)."""
    sharp = rect_im.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.4, percent=135, threshold=2))
    sharp = ImageEnhance.Contrast(sharp).enhance(1.12)
    arr = np.asarray(sharp, dtype=np.float32) / 255.0

    # Clean, airy early-morning color balance: crisp steel-blue glass with gentle warm sunrise kiss
    albedo = np.clip(
        np.power(arr, 1.08) * np.array([0.94, 0.98, 1.06], dtype=np.float32) + np.array([0.02, 0.025, 0.035], dtype=np.float32),
        0.0,
        1.0,
    )

    blur_im = sharp.convert("L").filter(ImageFilter.GaussianBlur(radius=12))
    local_base = np.asarray(blur_im, dtype=np.float32) / 255.0
    fine_im = sharp.convert("L").filter(ImageFilter.GaussianBlur(radius=1.6))
    fine_luma = np.asarray(fine_im, dtype=np.float32) / 255.0

    is_mullion = np.clip((fine_luma - local_base + 0.05) * 4.8, 0.0, 1.0)
    roughness = np.clip(0.16 + 0.58 * is_mullion, 0.12, 0.84)
    bump = np.clip(0.28 + 0.60 * is_mullion, 0.0, 1.0)

    return {
        "albedo": Image.fromarray((albedo * 255).astype(np.uint8), mode="RGB"),
        "roughness": Image.fromarray((roughness * 255).astype(np.uint8), mode="L"),
        "bump": Image.fromarray((bump * 255).astype(np.uint8), mode="L"),
    }


def build_shenzhen_morning_skyline(src_path: Path, out_path: Path) -> Image.Image:
    """Straighten ultra-wide lens tilt on Shenzhen Bay photo, key sky cleanly, and keep razor-sharp morning clarity."""
    im = Image.open(src_path).convert("RGB")
    w, h = im.size
    crop = im.crop((0, int(h * 0.10), w, int(h * 0.64))).resize((2048, 820), Image.Resampling.LANCZOS)

    # Keystone-straighten the wide-angle inward lean so Spring Bamboo & flanking glass towers stand plumb vertical!
    # In the raw ultra-wide photo, top edges converge inward slightly -> expand top horizontally to straighten verticals
    cw, ch = crop.size
    src_pts = [(cw * 0.045, 0.0), (cw * 0.955, 0.0), (float(cw), float(ch)), (0.0, float(ch))]
    dst_pts = [(0.0, 0.0), (float(cw), 0.0), (float(cw), float(ch)), (0.0, float(ch))]
    coeffs = _find_perspective_coeffs(dst_pts, src_pts)
    straight = crop.transform((cw, ch), Image.Transform.PERSPECTIVE, coeffs, resample=Image.Resampling.BICUBIC)

    # Mild micro-contrast crispness (no over-sharpening halos)
    straight = straight.filter(ImageFilter.UnsharpMask(radius=1.2, percent=120, threshold=3))
    arr = np.asarray(straight, dtype=np.float32) / 255.0
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1e-4)

    # Compute local Sobel/gradient magnitude so flood-fill NEVER eats textured glass skyscrapers!
    gray = luma
    gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
    edge = gx + gy
    edge_smooth = np.asarray(
        Image.fromarray((np.clip(edge * 5.2, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)),
        dtype=np.float32,
    ) / 255.0

    # Sky is smooth (low gradient) + daytime blue OR bright cloud!
    sky_cand = (
        (edge_smooth < 0.26)
        & (
            ((b > r + 0.045) & (luma > 0.36) & (b > 0.44))
            | ((luma > 0.70) & (sat < 0.25))
        )
    )
    sky_cand[int(ch * 0.91) :, :] = False

    is_sky = np.zeros((ch, cw), dtype=np.bool_)
    q = collections.deque()
    for x in range(cw):
        if sky_cand[0, x]:
            is_sky[0, x] = True
            q.append((0, x))
    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < ch and 0 <= nx < cw and not is_sky[ny, nx] and sky_cand[ny, nx]:
                is_sky[ny, nx] = True
                q.append((ny, nx))

    solid_cand = ~is_sky
    grounded = np.zeros((ch, cw), dtype=np.bool_)
    q2 = collections.deque()
    for x in range(cw):
        if solid_cand[ch - 1, x]:
            grounded[ch - 1, x] = True
            q2.append((ch - 1, x))
    while q2:
        cy, cx = q2.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < ch and 0 <= nx < cw and not grounded[ny, nx] and solid_cand[ny, nx]:
                grounded[ny, nx] = True
                q2.append((ny, nx))

    # Shave off any residual sky-blue anti-alias fringe cleanly, then soft anti-alias 0.8px
    grounded_u8 = Image.fromarray((grounded.astype(np.float32) * 255).astype(np.uint8), mode="L")
    alpha_eroded = grounded_u8.filter(ImageFilter.MinFilter(7))
    inner_core = np.asarray(grounded_u8.filter(ImageFilter.MinFilter(13)), dtype=np.float32) / 255.0
    alpha = np.asarray(alpha_eroded, dtype=np.float32) / 255.0
    bot_fade = np.linspace(1.0, 0.0, int(ch * 0.06), dtype=np.float32)
    alpha[ch - len(bot_fade) :, :] *= bot_fade[:, None]
    alpha_im = Image.fromarray((alpha * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius=0.8))
    alpha_s = np.clip((np.asarray(alpha_im, dtype=np.float32) / 255.0 - 0.14) / 0.86, 0.0, 1.0)

    # Crisp golden-hour / clear morning grade: retain full real architectural sharpness & sunlit glass gleam!
    morning_rgb = np.clip(
        np.power(arr, 1.12) * np.array([0.92, 0.95, 1.02], dtype=np.float32),
        0.0,
        1.0,
    )
    # Boundary sky-spill suppression: neutralize any remaining pale sky-blue fringe within 3px of silhouette edge
    rim_band = (alpha_s > 0.0) & (inner_core < 0.5)
    sky_spill = rim_band & (morning_rgb[:, :, 2] > morning_rgb[:, :, 0] + 0.06) & (luma > 0.42)
    if np.any(sky_spill):
        steel_luma = np.clip(luma[sky_spill] * 0.62, 0.14, 0.52)
        morning_rgb[sky_spill, 0] = steel_luma * 0.86
        morning_rgb[sky_spill, 1] = steel_luma * 0.92
        morning_rgb[sky_spill, 2] = steel_luma * 1.02
    rgba = np.dstack([(morning_rgb * 255).astype(np.uint8), (alpha_s * 255).astype(np.uint8)])
    out_im = Image.fromarray(rgba, mode="RGBA")
    out_im.save(out_path)
    return out_im


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p2 = Image.open(SRC_DIR / "photo2_shenzhen_skyline.jpg").convert("RGB")
    p4 = Image.open(SRC_DIR / "photo4_rainy_facades.jpg").convert("RGB")

    specs = [
        # All 4 quads are dead straight-on razor-sharp architectural facades (zero oblique streaking or distance blur!)
        ("facade_morning_01", p4, [(0.35, 0.16), (0.67, 0.16), (0.66, 0.52), (0.36, 0.52)]),
        ("facade_morning_02", p4, [(0.16, 0.17), (0.31, 0.18), (0.32, 0.51), (0.19, 0.50)]),
        ("facade_morning_03", p4, [(0.69, 0.06), (0.81, 0.06), (0.79, 0.49), (0.68, 0.49)]),
        # Crisp upper glass curtain wall + sky-atrium truss from Photo 4 center tower (razor sharp on right hero!)
        ("facade_morning_04", p4, [(0.34, 0.01), (0.70, 0.01), (0.69, 0.34), (0.35, 0.34)]),
    ]

    manifest = {"version": 1, "mood": "morning_clear", "facades": [], "skyline": "skyline_shenzhen_morning.png"}
    preview = Image.new("RGB", (1280, 920), (36, 62, 102))
    draw = ImageDraw.Draw(preview)

    for idx, (fid, src_im, quad) in enumerate(specs):
        rect = rectify_quad(src_im, quad, (512, 1024))
        maps = build_morning_pbr(rect)
        entry = {"id": fid}
        for k, img in maps.items():
            fn = f"{fid}_{k}.jpg"
            img.save(OUT_DIR / fn, quality=92)
            entry[k] = fn
        manifest["facades"].append(entry)
        x0 = idx * 320
        preview.paste(maps["albedo"].resize((290, 310), Image.Resampling.LANCZOS), (x0 + 15, 32))
        draw.text((x0 + 18, 8), f"{fid} (crisp morning)", fill=(255, 244, 210))

    sky_im = build_shenzhen_morning_skyline(SRC_DIR / "photo2_shenzhen_skyline.jpg", OUT_DIR / "skyline_shenzhen_morning.png")
    bg = Image.new("RGB", (1240, 496), (48, 86, 138))
    sky_thumb = sky_im.resize((1240, 496), Image.Resampling.LANCZOS)
    bg.paste(sky_thumb, (0, 0), sky_thumb)
    preview.paste(bg, (20, 385))
    draw.text((24, 358), "skyline_shenzhen_morning.png (Straightened Crisp Morning Shenzhen Bay Cutout)", fill=(255, 245, 215))

    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    prev_path = SRC_DIR / "morning_extracted_preview.png"
    preview.save(prev_path)
    print(f"Exported crisp morning photo PBR pack -> {OUT_DIR}")
    print(f"Preview -> {prev_path}")


if __name__ == "__main__":
    main()
