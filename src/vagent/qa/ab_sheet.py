"""Blind A/B side-by-side comparison sheet generator for Vagent visual QA (Pillow only).

Inspired by papercraft's ``ab_sheet.py``:
- Shuffles reference & candidate frames deterministically on a neutral mid-grey ground
- Labels panels strictly as A, B, C... (no filenames) and writes the answer key separately
- Supports repeatable ``--crop X,Y,W,H`` zoomed detail rows (for text kerning, edges, glow)
- Supports ``--reveal`` for fixed-order human-readable before/after delivery sheets
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

GROUND = (128, 128, 128)
STRIP = (96, 96, 96)
INK = (245, 245, 245)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_rgb(path: Path) -> Image.Image:
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, GROUND + (255,))
        im = Image.alpha_composite(bg, im)
    return im.convert("RGB")


def _font(px: int):
    try:
        return ImageFont.load_default(size=px)
    except (TypeError, OSError, AttributeError):
        return ImageFont.load_default()


def _resize_h(im: Image.Image, target_h: int, *, nearest: bool = False) -> Image.Image:
    w = max(1, round(im.width * target_h / max(1, im.height)))
    resample = Image.Resampling.NEAREST if nearest else Image.Resampling.LANCZOS
    return im.resize((w, target_h), resample)


def parse_crop(spec: str, ref_size: tuple[int, int]) -> list[float]:
    parts = [float(v.strip()) for v in spec.split(",")]
    if len(parts) != 4:
        raise ValueError(f"--crop expects X,Y,W,H, got {spec!r}")
    x, y, w, h = parts
    if max(x, y, w, h) > 1.0:
        x, w = x / ref_size[0], w / ref_size[0]
        y, h = y / ref_size[1], h / ref_size[1]
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > 1.0001 or y + h > 1.0001:
        raise ValueError(f"crop {spec!r} lies outside image bounds")
    return [round(x, 5), round(y, 5), round(w, 5), round(h, 5)]


def _cut(im: Image.Image, crop: list[float]) -> Image.Image:
    x, y, w, h = crop
    x0, y0 = round(x * im.width), round(y * im.height)
    x1, y1 = max(x0 + 1, round((x + w) * im.width)), max(y0 + 1, round((y + h) * im.height))
    return im.crop((x0, y0, x1, y1))


def _render_grid(
    panels: list[tuple[str, Image.Image]],
    cols: int,
    gap: int,
    strip_h: int,
    fnt,
) -> Image.Image:
    rows = math.ceil(len(panels) / cols)
    cw = max(p.width for _, p in panels)
    ph = max(p.height for _, p in panels)
    W = cols * cw + (cols + 1) * gap
    H = rows * (ph + strip_h) + (rows + 1) * gap
    block = Image.new("RGB", (W, H), GROUND)
    draw = ImageDraw.Draw(block)
    for idx, (label, img) in enumerate(panels):
        r, c = divmod(idx, cols)
        x0 = gap + c * (cw + gap)
        y0 = gap + r * (ph + strip_h + gap)
        draw.rectangle([x0, y0, x0 + cw - 1, y0 + strip_h - 1], fill=STRIP)
        tb = draw.textbbox((0, 0), label, font=fnt)
        tx = x0 + (cw - (tb[2] - tb[0])) // 2 - tb[0]
        ty = y0 + (strip_h - (tb[3] - tb[1])) // 2 - tb[1]
        draw.text((tx, ty), label, fill=INK, font=fnt)
        block.paste(img, (x0 + (cw - img.width) // 2, y0 + strip_h + (ph - img.height) // 2))
    return block


def build_ab_sheet(
    candidates: list[Path],
    out_path: Path,
    *,
    ref: Path | None = None,
    key_path: Path | None = None,
    seed: int | None = None,
    height: int | None = None,
    cols: int | None = None,
    gap: int = 24,
    crops: list[str] | None = None,
    crop_height: int | None = None,
    nearest: bool = False,
    reveal: bool = False,
) -> dict[str, Any]:
    files = ([Path(ref)] if ref else []) + [Path(c) for c in candidates]
    if len(files) < 2:
        raise ValueError("build_ab_sheet requires at least two images")
    for f in files:
        if not f.is_file():
            raise FileNotFoundError(f"Image not found: {f}")

    hashes = [_sha256(f) for f in files]
    roles = (["reference"] if ref else []) + ["candidate"] * len(candidates)
    items = [{"file": str(f.resolve()), "role": role, "sha256": h} for f, role, h in zip(files, roles, hashes)]

    used_seed = seed
    if used_seed is None:
        used_seed = int(hashlib.sha256("".join(sorted(hashes)).encode()).hexdigest()[:8], 16)
    if not reveal:
        random.Random(used_seed).shuffle(items)

    labels = [chr(ord("A") + i) if i < 26 else f"Z{i - 25}" for i in range(len(items))]
    if reveal:
        labels = [
            ("REF " if it["role"] == "reference" else "") + Path(it["file"]).stem[:40]
            for it in items
        ]

    images = [_load_rgb(Path(it["file"])) for it in items]
    panel_h = height or min(900, min(im.height for im in images))
    n_cols = cols or (len(images) if len(images) <= 3 else math.ceil(math.sqrt(len(images))))
    strip_h = max(28, round(panel_h * 0.06))
    fnt = _font(round(strip_h * 0.62))

    blocks = [_render_grid([(lab, _resize_h(im, panel_h)) for lab, im in zip(labels, images)], n_cols, gap, strip_h, fnt)]
    parsed_crops = [parse_crop(c, _load_rgb(files[0]).size) for c in (crops or [])]
    ch = crop_height or max(160, panel_h // 2)
    for c_idx, c_box in enumerate(parsed_crops, 1):
        c_panels = [(f"{lab} · crop {c_idx}", _resize_h(_cut(im, c_box), ch, nearest=nearest)) for lab, im in zip(labels, images)]
        blocks.append(_render_grid(c_panels, n_cols, gap, strip_h, fnt))

    total_w = max(b.width for b in blocks)
    total_h = sum(b.height for b in blocks)
    canvas = Image.new("RGB", (total_w, total_h), GROUND)
    y_cur = 0
    for b in blocks:
        canvas.paste(b, ((total_w - b.width) // 2, y_cur))
        y_cur += b.height

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)

    resolved_key = Path(key_path) if key_path else (out_path.parent / "keys" / f"{out_path.stem}.json")
    resolved_key.parent.mkdir(parents=True, exist_ok=True)
    key_payload = {
        "sheet": str(out_path.resolve()),
        "blind": not reveal,
        "seed": used_seed,
        "crops": parsed_crops,
        "labels": {lab: it for lab, it in zip(labels, items)},
    }
    resolved_key.write_text(json.dumps(key_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"sheet": str(out_path), "key": str(resolved_key), "labels": labels, "blind": not reveal}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build a blind A/B side-by-side QA sheet with separate answer key.")
    ap.add_argument("candidates", nargs="+", type=Path, help="candidate image(s); without --ref pass at least 2")
    ap.add_argument("--ref", type=Path, help="optional reference image shuffled in with candidates")
    ap.add_argument("--out", required=True, type=Path, help="output sheet PNG/JPG path")
    ap.add_argument("--key", type=Path, help="answer key JSON path (default: <out dir>/keys/<stem>.json)")
    ap.add_argument("--seed", type=int, help="shuffle seed (default: content-derived)")
    ap.add_argument("--height", type=int, help="panel height in px (default: <= 900)")
    ap.add_argument("--cols", type=int, help="columns per row")
    ap.add_argument("--crop", action="append", default=[], metavar="X,Y,W,H", help="detail zoom crop region")
    ap.add_argument("--nearest", action="store_true", help="pixel-exact nearest-neighbor enlargement for crops")
    ap.add_argument("--reveal", action="store_true", help="non-blind human delivery sheet with filenames")
    args = ap.parse_args(argv)

    res = build_ab_sheet(
        args.candidates,
        args.out,
        ref=args.ref,
        key_path=args.key,
        seed=args.seed,
        height=args.height,
        cols=args.cols,
        crops=args.crop,
        nearest=args.nearest,
        reveal=args.reveal,
    )
    print(f"wrote sheet: {res['sheet']} (key: {res['key']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
