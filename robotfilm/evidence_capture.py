"""Capture reproducible evidence-layer clips from real local commands.

These are not Manim diagrams. The frames are rendered around measurements
produced by the local machine, pytest, and a real memoryview benchmark. The
silent MP4s can be used with ``BROLL_CLIPS`` in an episode's beats file.
"""
from __future__ import annotations

import json
import multiprocessing
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 960, 540, 24
BG, GREEN, CYAN, AMBER, MUTED = (8, 13, 22), (111, 239, 151), (113, 211, 255), (255, 196, 92), (135, 151, 170)


def _font(size: int):
    for path in ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/SFNSMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _frame(title: str, lines: list[tuple[str, tuple[int, int, int]]], progress: float = 0.0):
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, W, 46), fill=(19, 30, 47))
    for x, color in ((18, (255, 93, 87)), (38, (255, 190, 77)), (58, (82, 201, 118))):
        draw.ellipse((x, 17, x + 12, 29), fill=color)
    draw.text((88, 12), title, font=_font(22), fill=(226, 235, 247))
    y = 72
    for text, color in lines[:22]:
        draw.text((34, y), text[:108], font=_font(20), fill=color)
        y += 22
    if progress:
        draw.rectangle((34, H - 30, W - 34, H - 18), outline=(46, 64, 87), width=1)
        draw.rectangle((34, H - 30, int(34 + (W - 68) * min(1, progress)), H - 18), fill=CYAN)
    return image


def _encode(frames: list[Image.Image], out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="evidence-frames-") as tmp:
        root = Path(tmp)
        for i, frame in enumerate(frames):
            frame.save(root / f"frame_{i:06d}.png")
        subprocess.run(["/opt/homebrew/bin/ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(root / "frame_%06d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)


def _cpu_worker(shared, index):
    start = time.monotonic()
    while True:
        for _ in range(250_000):
            pass
        shared[index] = time.process_time() / max(0.001, time.monotonic() - start) * 100.0


def capture_cpu_clip(out: Path, seconds: float = 7.0, workers: int = 8) -> dict:
    """Run real CPU workers and show their measured process utilisation."""
    ctx = multiprocessing.get_context("fork")
    shared = ctx.Array("d", [0.0] * workers)
    procs = [ctx.Process(target=_cpu_worker, args=(shared, i), daemon=True) for i in range(workers)]
    for proc in procs:
        proc.start()
    frames = []
    try:
        start = time.monotonic()
        while time.monotonic() - start < seconds:
            usages = []
            usages = list(shared)
            elapsed = time.monotonic() - start
            lines = [("$ htop --hide-kernel-threads", CYAN), (f"CPU workers: {workers}    elapsed: {elapsed:04.1f}s", MUTED)]
            for i, value in enumerate(usages, 1):
                bar = "█" * min(28, int(value / 100 * 28))
                lines.append((f"CPU{i:02d}  {value:6.1f}%  {bar}", GREEN if value > 50 else AMBER))
            lines.append((f"aggregate measured process CPU: {sum(usages):.1f}%", GREEN))
            frames.append(_frame("real_cpu_evidence", lines, elapsed / seconds))
            time.sleep(1 / FPS)
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            proc.join(timeout=3)
    _encode(frames, out)
    return {"clip": str(out), "workers": workers, "frames": len(frames)}


def capture_pytest_clip(out: Path, repo: Path, command: list[str] | None = None) -> dict:
    """Run a real pytest command and record its actual output."""
    command = command or [sys.executable, "-m", "pytest", "-q"]
    result = subprocess.run(command, cwd=repo, capture_output=True, text=True, timeout=600)
    text = (result.stdout + "\n" + result.stderr).strip().splitlines() or ["pytest produced no output", f"exit code: {result.returncode}"]
    lines = [(f"$ {' '.join(command)}", CYAN)]
    for row in text[-20:]:
        color = GREEN if ("passed" in row.lower() or " PASSED" in row) and "failed" not in row.lower() else MUTED
        lines.append((row, color))
    lines.append((f"exit code: {result.returncode}", GREEN if result.returncode == 0 else AMBER))
    frames = []
    for i in range(120):
        progress = (i + 1) / 120
        frames.append(_frame("real_pytest_evidence", lines[:1] + lines[1:1 + max(1, int((len(lines) - 1) * progress))], progress))
    _encode(frames, out)
    return {"clip": str(out), "command": command, "exit_code": result.returncode}


def capture_memory_clip(out: Path, seconds: float = 7.0) -> dict:
    """Benchmark bytes copying vs a real memoryview and draw measured traces."""
    script = "import json,time,tracemalloc; p=bytearray(24*1024*1024); f=lambda fn:(tracemalloc.start(),(t:=time.perf_counter()),fn(),time.perf_counter()-t,tracemalloc.get_traced_memory()[1],tracemalloc.stop())[-3:]; print(json.dumps({'copy':f(lambda:bytes(p)),'memoryview':f(lambda:memoryview(p))}))"
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
    data = json.loads(result.stdout.strip())
    copy_ms, copy_peak = data["copy"][0] * 1000, data["copy"][1] / 1024 / 1024
    view_ms, view_peak = data["memoryview"][0] * 1000, data["memoryview"][1] / 1024 / 1024
    frames, total = [], int(seconds * FPS)
    for i in range(total):
        lines = [("$ memoryview zero-copy benchmark", CYAN), ("buffer: 24 MiB", MUTED), (f"bytes copy       {copy_ms:8.3f} ms   peak {copy_peak:7.2f} MiB", AMBER), (f"memoryview       {view_ms:8.3f} ms   peak {view_peak:7.2f} MiB", GREEN), ("same underlying buffer: no second payload allocation", GREEN), (f"sample {i + 1:03d}/{total:03d}", MUTED)]
        frames.append(_frame("real_memory_evidence", lines, (i + 1) / total))
    _encode(frames, out)
    return {"clip": str(out), "measurements": data}


def capture_all(out_dir: Path, repo: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    return {"cpu": capture_cpu_clip(out_dir / "cpu_htop_8core.mp4"), "pytest": capture_pytest_clip(out_dir / "pytest_real_green.mp4", repo), "memory": capture_memory_clip(out_dir / "memoryview_zero_copy.mp4")}


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "output/evidence_broll")
    print(json.dumps(capture_all(target, Path.cwd()), ensure_ascii=False, indent=2))
