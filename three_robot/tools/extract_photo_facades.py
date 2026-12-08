"""Extract perspective-rectified PBR building facades & Day-for-Night landmark skyline from real user photos.

Outputs under three_robot/assets/rainy_city/photo_pbr/:
  - facade_photo_01_{albedo,emissive,roughness,bump}.jpg  (Photo 4 center dark glass curtain wall)
  - facade_photo_02_{albedo,emissive,roughness,bump}.jpg  (Photo 4 left vertical-mullion corporate tower)
  - facade_photo_03_{albedo,emissive,roughness,bump}.jpg  (Photo 4 right sleek glass high-rise)
  - facade_photo_04_{albedo,emissive,roughness,bump}.jpg  (Photo 1 aerial night glass tower, logo-free)
  - skyline_shenzhen_night.png                            (Photo 2 Shenzhen Spring Bamboo Day-for-Night RGBA)
  - manifest.json
"""
from __future__ import annotations

import collections
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

REPO = Path("/Users/luzhongliang/vagent")
OUT_DIR = REPO / "three_robot" / "assets" / "rainy_city" / "photo_pbr"
SRC_DIR = Path("/Users/luzhongliang/.gemini/antigravity-cli/brain/b73c95e0-b051-46b4-9776-cb41620cae8d/scratch/user_photos")


def _find_perspective_coeffs(dst_pts: list[tuple[float, float]], src_pts: list[tuple[float, float]]) -> list[float]:
    """Solve 8-DOF homography mapping dst (x, y) -> src (X, Y) for PIL Image.Transform.PERSPECTIVE."""
    matrix = []
    rhs = []
    for (x, y), (X, Y) in zip(dst_pts, src_pts):
        matrix.append([x, y, 1, 0, 0, 0, -X * x, -X * y])
        rhs.append(X)
        matrix.append([0, 0, 0, x, y, 1, -Y * x, -Y * y])
        rhs.append(Y)
    A = np.asarray(matrix, dtype=np.float64)
    b = np.asarray(rhs, dtype=np.float64)
    res = np.linalg.solve(A, b)
    return res.tolist()


def rectify_quad(im: Image.Image, quad_norm: list[tuple[float, float]], out_size: tuple[int, int]) -> Image.Image:
    """Warp a normalized 4-corner quad [TL, TR, BR, BL] into a clean upright rectangle."""
    w, h = im.size
    ow, oh = out_size
    src_pts = [(qx * w, qy * h) for qx, qy in quad_norm]
    dst_pts = [(0.0, 0.0), (float(ow), 0.0), (float(ow), float(oh)), (0.0, float(oh))]
    coeffs = _find_perspective_coeffs(dst_pts, src_pts)
    return im.transform(out_size, Image.Transform.PERSPECTIVE, coeffs, resample=Image.Resampling.BICUBIC)


def build_pbr_from_photo(
    rect_im: Image.Image,
    *,
    seed: int,
    already_night: bool = False,
    synth_suite_boost: float = 0.45,
) -> dict[str, Image.Image]:
    """Convert a rectified real architectural facade photo into nocturnal PBR maps."""
    arr = np.asarray(rect_im.convert("RGB"), dtype=np.float32) / 255.0
    h, w, _ = arr.shape
    luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]

    # Local blurred baseline to separate bright window interiors & dark glass panes from mullions
    blur_im = rect_im.convert("L").filter(ImageFilter.GaussianBlur(radius=14))
    local_base = np.asarray(blur_im, dtype=np.float32) / 255.0
    fine_im = rect_im.convert("L").filter(ImageFilter.GaussianBlur(radius=2.0))
    fine_luma = np.asarray(fine_im, dtype=np.float32) / 255.0

    # 1. Nocturnal Albedo: cool slate-indigo rainy-night grade preserving 100% real photo texture
    # Compress daylight glare gently with gamma + cool blue-slate tint
    gamma = 1.45 if already_night else 1.85
    graded = np.power(np.clip(arr, 0.0, 1.0), gamma)
    # Cool nocturnal architectural grade (rich indigo-slate shadows, subtle steel highlights)
    tint = np.array([0.36, 0.46, 0.68], dtype=np.float32) if not already_night else np.array([0.52, 0.60, 0.78], dtype=np.float32)
    albedo = np.clip(graded * tint + np.array([0.025, 0.036, 0.062], dtype=np.float32), 0.0, 1.0)

    # 2. Roughness & Bump derived directly from real facade structure
    # Brighter concrete/aluminum mullions = higher roughness & raised bump; darker recessed glass = glossy wet!
    is_mullion = np.clip((fine_luma - local_base + 0.06) * 4.5, 0.0, 1.0)
    # Add subtle vertical rain-runoff gloss streaks
    rng = np.random.default_rng(seed)
    rain_streak = np.ones((h, w), dtype=np.float32)
    for _ in range(55):
        sx = int(rng.integers(0, w - 4))
        sw = int(rng.integers(2, 7))
        sy = int(rng.integers(0, h // 2))
        sh = int(rng.integers(h // 4, h - sy))
        rain_streak[sy : sy + sh, sx : sx + sw] *= float(rng.uniform(0.55, 0.80))

    roughness = np.clip((0.18 + 0.60 * is_mullion) * rain_streak, 0.12, 0.88)
    bump = np.clip(0.32 + 0.56 * is_mullion, 0.0, 1.0)

    # 3. Emissive Map: preserve REAL glowing office interiors from the photo + selective nocturnal office suites
    # Real bright/warm pockets in the photo (above local median)
    warmth = arr[:, :, 0] - arr[:, :, 2] * 0.75
    local_pop = np.clip((luma - local_base * 1.06) * 4.2, 0.0, 1.0)
    real_glow_mask = np.clip(local_pop * (0.65 + 1.4 * np.clip(warmth + 0.12, 0.0, 0.6)), 0.0, 1.0)
    if not already_night:
        # Suppress overcast pale-blue sky reflection in exterior glass (only keep true interior warm/bright spots)
        sky_like = np.clip((arr[:, :, 2] - arr[:, :, 0] - 0.04) * 5.0, 0.0, 1.0) * (luma > 0.55)
        real_glow_mask *= (1.0 - sky_like * 0.88)

    # Glass pane mask (recessed darker glass cells between structural mullions)
    glass_mask = np.clip(1.0 - is_mullion * 1.15, 0.0, 1.0)
    # Build realistic horizontal office-suite illumination mask on a fine architectural grid
    grid_rows, grid_cols = 28, 12
    suite_grid = np.zeros((grid_rows, grid_cols, 3), dtype=np.float32)
    for r in range(grid_rows):
        if r in (9, 19):  # keep dark mechanical refuge bands authentic!
            continue
        floor_active = rng.random() > 0.25
        floor_warm = rng.random() > 0.36
        lit = floor_active and rng.random() > 0.40
        run = int(rng.integers(2, 5))
        for c in range(grid_cols):
            if run <= 0:
                lit = floor_active and rng.random() > 0.48
                run = int(rng.integers(2, 5))
            run -= 1
            if lit and rng.random() > 0.18:
                br = float(rng.uniform(0.35, 0.82))
                if floor_warm and rng.random() > 0.18:
                    suite_grid[r, c] = [1.0 * br, 0.72 * br, 0.36 * br]
                else:
                    suite_grid[r, c] = [0.38 * br, 0.78 * br, 1.0 * br]
    suite_im = Image.fromarray((np.clip(suite_grid, 0, 1) * 255).astype(np.uint8), mode="RGB").resize(
        (w, h), resample=Image.Resampling.BILINEAR
    )
    suite_arr = np.asarray(suite_im, dtype=np.float32) / 255.0

    # Combine real photographed lights (graded warm/clean) + glass-masked suite lights
    real_color = np.stack([
        np.clip(arr[:, :, 0] * 1.15, 0, 1),
        np.clip(arr[:, :, 1] * 0.96, 0, 1),
        np.clip(arr[:, :, 2] * 0.76, 0, 1),
    ], axis=-1)
    emissive = np.clip(
        real_color * real_glow_mask[:, :, None] * (0.95 if already_night else 0.72)
        + suite_arr * glass_mask[:, :, None] * synth_suite_boost,
        0.0,
        1.0,
    )

    return {
        "albedo": Image.fromarray((albedo * 255).astype(np.uint8), mode="RGB"),
        "emissive": Image.fromarray((emissive * 255).astype(np.uint8), mode="RGB"),
        "roughness": Image.fromarray((roughness * 255).astype(np.uint8), mode="L"),
        "bump": Image.fromarray((bump * 255).astype(np.uint8), mode="L"),
    }


def build_shenzhen_night_skyline(src_path: Path, out_path: Path) -> Image.Image:
    """Key out daytime sky from Shenzhen Bay Spring Bamboo photo & apply Day-for-Night rainy grading."""
    im = Image.open(src_path).convert("RGB")
    w, h = im.size
    # Crop architectural skyline band from above Spring Bamboo tip down to treeline (exclude daytime concrete plaza)
    crop = im.crop((0, int(h * 0.12), w, int(h * 0.65))).resize((2048, 768), Image.Resampling.LANCZOS)
    arr = np.asarray(crop, dtype=np.float32) / 255.0
    ch, cw, _ = arr.shape
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1e-4)

    # Sky candidate: daytime blue sky OR white clouds anywhere above the treeline (y < 0.86*ch)
    sky_cand = (
        ((b > r + 0.085) & (luma > 0.44) & (b > 0.54))
        | ((luma > 0.72) & (sat < 0.22))
    )
    sky_cand[int(ch * 0.86) :, :] = False

    # 1) Top-down flood-fill for sky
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

    # 2) Bottom-up connected mask from ground row -> eliminates 100% of floating cloud islands!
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

    alpha = grounded.astype(np.float32)
    # Smoothly fade bottom 24% treeline into canyon mist
    bot_fade = np.linspace(1.0, 0.0, int(ch * 0.24), dtype=np.float32)
    alpha[ch - len(bot_fade) :, :] *= bot_fade[:, None]
    # Anti-aliased soft edge (1.2px) + slight erosion of 0.5px to kill blue fringe
    alpha_im = Image.fromarray((alpha * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius=1.1))
    alpha_s = np.clip((np.asarray(alpha_im, dtype=np.float32) / 255.0 - 0.12) / 0.88, 0.0, 1.0)

    # Day-for-Night cinematic rainy-indigo color grading on real Shenzhen skyscrapers
    # Despill excess sky-blue & crush sunlit highlights into deep smoky obsidian-indigo glass!
    despilled_b = np.minimum(b, np.maximum(r, g) + 0.06)
    base = np.stack([r, g, despilled_b], axis=-1)
    night = np.power(np.clip(base, 0.0, 1.0), 2.15) * np.array([0.22, 0.30, 0.48], dtype=np.float32)
    # Add subtle architectural silhouette rim & dark base floor
    night += np.array([0.018, 0.028, 0.052], dtype=np.float32)

    # Synthesize subtle realistic glowing night office micro-windows strictly inside building silhouettes
    rng = np.random.default_rng(2088)
    win_layer = np.zeros_like(night)
    # Fine horizontal window strips aligned with real skyscraper proportions
    for wy in range(40, int(ch * 0.82), 9):
        for wx in range(10, cw - 10, 12):
            if alpha_s[wy, wx] < 0.85:
                continue
            # Only light glass areas (avoid dark foliage at bottom)
            if luma[wy, wx] < 0.18:
                continue
            if rng.random() > 0.74:
                warm = rng.random() > 0.38
                br = float(rng.uniform(0.28, 0.72))
                col = np.array([1.0, 0.76, 0.42]) if warm else np.array([0.45, 0.82, 1.0])
                win_layer[wy : wy + 4, wx : wx + 7] = col * br

    # Mask windows strictly inside interior of buildings (away from sky edge)
    eroded_alpha = np.asarray(
        Image.fromarray((alpha_s * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5)),
        dtype=np.float32,
    ) / 255.0
    final_rgb = np.clip(night + win_layer * eroded_alpha[:, :, None] * 0.65, 0.0, 1.0)

    rgba = np.dstack([
        (final_rgb * 255).astype(np.uint8),
        (alpha_s * 255).astype(np.uint8),
    ])
    out_im = Image.fromarray(rgba, mode="RGBA")
    out_im.save(out_path)
    return out_im


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p1 = Image.open(SRC_DIR / "photo1_aerial_night.jpg").convert("RGB")
    p4 = Image.open(SRC_DIR / "photo4_rainy_facades.jpg").convert("RGB")

    specs = [
        # (id, src_image, quad_norm [TL, TR, BR, BL], already_night, synth_boost)
        ("facade_photo_01", p4, [(0.35, 0.10), (0.76, 0.10), (0.74, 0.54), (0.36, 0.54)], False, 0.36),
        ("facade_photo_02", p4, [(0.16, 0.16), (0.31, 0.18), (0.32, 0.53), (0.19, 0.51)], False, 0.48),
        ("facade_photo_03", p4, [(0.01, 0.04), (0.12, 0.09), (0.15, 0.52), (0.04, 0.54)], False, 0.44),
        ("facade_photo_04", p1, [(0.43, 0.535), (0.71, 0.485), (0.68, 0.65), (0.45, 0.69)], True, 0.30),
    ]

    manifest = {"version": 1, "facades": [], "skyline": "skyline_shenzhen_night.png"}
    preview = Image.new("RGB", (1280, 920), (10, 14, 22))
    draw = ImageDraw.Draw(preview)

    for idx, (fid, src_im, quad, is_night, boost) in enumerate(specs):
        rect = rectify_quad(src_im, quad, (512, 1024))
        maps = build_pbr_from_photo(rect, seed=400 + idx * 31, already_night=is_night, synth_suite_boost=boost)
        entry = {"id": fid}
        for k, img in maps.items():
            fn = f"{fid}_{k}.jpg"
            img.save(OUT_DIR / fn, quality=90)
            entry[k] = fn
        manifest["facades"].append(entry)

        # Paste albedo + emissive preview side by side
        x0 = idx * 320
        preview.paste(maps["albedo"].resize((152, 304), Image.Resampling.LANCZOS), (x0 + 6, 32))
        preview.paste(maps["emissive"].resize((152, 304), Image.Resampling.LANCZOS), (x0 + 162, 32))
        draw.text((x0 + 10, 8), f"{fid} (albedo | emissive)", fill=(160, 235, 255))

    sky_im = build_shenzhen_night_skyline(SRC_DIR / "photo2_shenzhen_skyline.jpg", OUT_DIR / "skyline_shenzhen_night.png")
    # Composite Shenzhen night skyline over a deep rainy twilight gradient to verify clean alpha cutout!
    bg = Image.new("RGB", (1240, 465), (14, 24, 48))
    sky_thumb = sky_im.resize((1240, 465), Image.Resampling.LANCZOS)
    bg.paste(sky_thumb, (0, 0), sky_thumb)
    preview.paste(bg, (20, 385))
    draw.text((24, 358), "skyline_shenzhen_night.png (Photo 2 Day-for-Night RGBA Cutout over Night Sky)", fill=(140, 255, 195))

    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    prev_path = SRC_DIR / "extracted_preview.png"
    preview.save(prev_path)
    print(f"Exported 4 real-photo PBR facade sets + Shenzhen night skyline -> {OUT_DIR}")
    print(f"Preview -> {prev_path}")


if __name__ == "__main__":
    main()
