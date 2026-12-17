"""Command line for importing local reference footage."""
from __future__ import annotations

import json
from pathlib import Path
import sys


def register(sub):
    x = sub.add_parser("x", help="import X / Twitter reference footage")
    commands = x.add_subparsers(dest="x_command", required=True)
    fetch = commands.add_parser("download", help="download the best available MP4 reference videos")
    fetch.add_argument("urls", nargs="*", metavar="URL", help="post URL, optionally ending in /video/N")
    fetch.add_argument("--batch", metavar="FILE", help="UTF-8 list of post URLs, one per line (- for stdin)")
    fetch.add_argument("--out", type=Path, help="library directory (default paths.references/x)")
    fetch.add_argument("--json", action="store_true", help="print a machine-readable batch report")


def run(args) -> int:
    from .x import default_directory, download_many

    urls = list(args.urls)
    if args.batch:
        try:
            text = (sys.stdin.read() if args.batch == "-" else
                    Path(args.batch).expanduser().read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError) as exc:
            print(f"无法读取 UTF-8 链接清单（{exc}）", file=sys.stderr)
            return 2
        for line in text.lstrip("\ufeff").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line)
    if not urls:
        print("请提供至少一个 X 帖子链接或使用 --batch FILE。", file=sys.stderr)
        return 2

    root = (args.out or default_directory()).expanduser().resolve()
    results = []
    for item in download_many(urls, root):
        results.append(item)
        if args.json:
            continue
        if item["status"] == "failed":
            print(f"[{item['index']}] 失败  {item['error']}", file=sys.stderr)
            continue
        label = "已下载" if item["status"] == "downloaded" else "已去重"
        print(f"[{item['index']}] {label}  {item['source_url']}")
        for video in item["videos"]:
            print(f"  {video['width']}×{video['height']}  {root / video['file']}")
    counts = {name: sum(r["status"] == name for r in results)
              for name in ("downloaded", "duplicate", "failed")}
    if args.json:
        print(json.dumps({"directory": str(root), "counts": counts, "results": results},
                         ensure_ascii=False, indent=2))
    else:
        print(f"按链接统计  已下载 {counts['downloaded']}  已去重 {counts['duplicate']}  失败 {counts['failed']}")
    return int(bool(counts["failed"]))
