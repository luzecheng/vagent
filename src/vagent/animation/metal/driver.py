"""Render a validated scene with the packaged Metal worker and stream verified checkpoints."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from ...qa.motion import digest, fingerprint
from .. import plate_worker, proofs, series_cache
from . import scene

NATIVE = Path(__file__).with_name("native")


def identity():
    """Invalidate plates on changes to shaders, geometry, interpolation or host."""
    sources = [Path(__file__), Path(scene.__file__), NATIVE / "render.mm", NATIVE / "film.metal",
               *sorted(NATIVE.glob("*.hpp"))]
    return fingerprint(["metal-v1", sys.platform, platform.machine(), platform.release(),
                        [(p.name, digest(p)) for p in sources]])


def _compile(binary):
    if sys.platform != "darwin":
        raise RuntimeError("Metal 需要 macOS 和可用的 Metal GPU，未切换渲染器")
    compiler = Path("/usr/bin/clang++")
    if not compiler.is_file():
        raise RuntimeError("请先安装 Xcode Command Line Tools（xcode-select --install）")
    args = [str(compiler), "-std=c++17", "-O3", "-fobjc-arc", "-framework", "Metal",
            "-framework", "Foundation", "-framework", "CoreGraphics", "-framework", "ImageIO",
            str(NATIVE / "render.mm"), "-o", str(binary)]
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"Metal 编译失败，请检查 Xcode Command Line Tools。{result.stderr[-1200:]}")


def _batches(board, todo, preview, data, floor):
    # Limit scratch space even for high object counts. Never expand an entire film into RAM.
    it = iter(todo)
    while True:
        pending = []
        if shutil.disk_usage(data.parent).free < floor + 16 * 1024**2:
            raise proofs.LowSpace("写入 Metal 场景前磁盘空间不足，已保留渲染进度")
        with data.open("wb") as out:
            for number in it:
                row = scene.frame(board, number, preview=preview)
                out.write(json.dumps(row, allow_nan=False, separators=(",", ":")).encode() + b"\n")
                pending.append(number)
                if out.tell() >= 12 * 1024**2:
                    break
        if not pending:
            return
        yield pending


def _run(binary, data, folder, pending, commit):
    with subprocess.Popen([str(binary), str(NATIVE / "film.metal"), str(data), str(folder)],
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True) as worker:
        count = 0
        try:
            for line in worker.stdout:
                if count >= len(pending) or line.strip() != str(pending[count]):
                    raise RuntimeError("Metal 返回的帧号与渲染计划不符")
                commit(pending[count])
                count += 1
            code = worker.wait()
        except BaseException:
            worker.kill()
            raise
        if code == 3:
            raise RuntimeError("当前进程无法访问 Metal GPU。请在有 GPU 权限的 macOS 终端运行")
        if code or count != len(pending):
            raise RuntimeError(f"Metal 渲染中断（退出码 {code}，{count}/{len(pending)} 帧），可重新运行续渲")


def draw(board, preview, todo, keys, cache, folder, size, floor):
    def commit(n):
        jpg = folder / f"{n:06}.jpg"
        if not series_cache._valid_image(jpg, size):
            raise RuntimeError(f"Metal 第 {n} 帧尺寸或文件无效")
        plate_worker.checkpoint(cache, n, keys[n], jpg)
        if shutil.disk_usage(cache).free < floor:
            raise proofs.LowSpace("Metal 渲染时可用空间不足，已保留完成的帧")

    # Only run our own just-compiled binary, never an executable in a project or shared cache.
    with TemporaryDirectory(prefix="vagent-metal-") as tmp:
        binary = Path(tmp) / "renderer"
        _compile(binary)
        data = folder / "frames.ndjson"
        for pending in _batches(board, todo, preview, data, floor):
            _run(binary, data, folder, pending, commit)

