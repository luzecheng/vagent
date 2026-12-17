"""Download X posts into a content-addressed reference video library."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Iterable

from .. import config
from ..run_manifest import sha256_file
from .media import DownloadError, make_mp4, require_ffmpeg

_POST = re.compile(
    r"https?://(?:(?:www|mobile|m)\.)?(?:x|twitter)\.com/"
    r"(?P<prefix>(?:i/web|[a-z0-9_]+)/status|statuses)/(?P<post>[1-9][0-9]{0,19})"
    r"(?:/video/(?P<video>[1-9][0-9]{0,2}))?/?(?:[?#][^\s]*)?",
    re.ASCII | re.IGNORECASE,
)
_FIELDS = ("id", "title", "uploader", "uploader_id", "channel_id", "timestamp", "format_id")


@dataclass(frozen=True)
class Post:
    url: str
    post_id: str
    video: int | None

    @classmethod
    def parse(cls, url: str) -> Post:
        match = _POST.fullmatch(url.strip())
        if not match:
            raise DownloadError("需要 x.com 或 twitter.com 的帖子链接，可带 /video/N。")
        prefix, post, video = match.groups()
        suffix = f"/video/{video}" if video else ""
        return cls(f"https://x.com/{prefix}/{post}{suffix}", post, int(video) if video else None)

    @property
    def key(self) -> str:
        # Media positions can include photos. A playlist index is not a /video/N index.
        return f"{self.post_id}-video-{self.video}" if self.video else self.post_id


def default_directory() -> Path:
    return Path(config.load()["paths"]["references"]) / "x"


def _yt_dlp() -> str:
    local = Path(sys.executable).with_name("yt-dlp")
    exe = shutil.which(str(local)) or shutil.which("yt-dlp")
    if not exe:
        raise DownloadError("找不到 yt-dlp，请安装 yt-dlp 或 Vagent 的 x 可选依赖。")
    return exe


def _fetch(post: Post, stage: Path) -> list[dict]:
    # Whitelist public fields. Full info JSON can include expiring CDN URLs and headers.
    template = "after_move:%(.{" + ",".join((*_FIELDS, "filepath")) + "})j"
    cmd = [
        _yt_dlp(), "--ignore-config", "--no-plugin-dirs", "--no-cache-dir",
        "--use-extractors", "^twitter$", "--no-simulate", "--quiet", "--no-progress",
        "--abort-on-error", "--abort-on-unavailable-fragments", "--socket-timeout", "25",
        "--retries", "3", "--fragment-retries", "3",
        "--no-playlist" if post.video else "--yes-playlist",
        # If audio exists only in a lower-resolution mux, keep that mux alongside
        # the best picture until make_mp4 maps the first video and first audio.
        "--format", "bv*+ba/bv*+b/bv*", "--video-multistreams",
        "--format-sort-force", "--format-sort", "res,fps,br",
        "--merge-output-format", "mkv", "--output", "%(autonumber)05d.%(ext)s",
        "--print", template, "--", post.url,
    ]
    result = subprocess.run(cmd, cwd=stage, capture_output=True, timeout=3600,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        # Avoid echoing request headers, URLs or tokens in subprocess diagnostics.
        error = result.stderr.lower()
        if any(s in error for s in ("no video", "not a video", "no formats")):
            raise DownloadError("该帖子或指定位置没有可下载的视频。")
        if any(s in error for s in ("login", "log in", "protected", "private", "403")):
            raise DownloadError("X 限制了访问，请检查帖子是否公开。")
        if "429" in error or "rate limit" in error:
            raise DownloadError("X 请求频率受限，请稍后重试。")
        raise DownloadError(f"yt-dlp 下载失败（退出码 {result.returncode}），请检查链接、网络或更新 yt-dlp。")
    entries = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    if not entries or (post.video and len(entries) != 1):
        raise DownloadError("yt-dlp 返回的视频数量与请求不符。")
    if not all(isinstance(entry, dict) and entry.get("id") and entry.get("filepath") for entry in entries):
        raise DownloadError("yt-dlp 返回的视频记录不完整。")
    return entries


def _intact(root: Path, digest: str) -> bool:
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        return False
    path = root / f"{digest}.mp4"
    return not path.is_symlink() and sha256_file(path) == digest


def _cached(root: Path, record: Path, post: Post) -> dict | None:
    if not record.is_file():
        return None
    try:
        data = json.loads(record.read_text(encoding="utf-8"))
        if (data["platform"] != "x" or data["post_id"] != post.post_id
                or data["video_position"] != post.video or not data["saved_at"]
                or not isinstance(data["source_url"], str) or Post.parse(data["source_url"]).key != post.key):
            return None
        videos = data["videos"]
        if not isinstance(videos, list) or not videos or (post.video and len(videos) != 1):
            return None
        for video in videos:
            if (not video["id"] or not all(isinstance(video[k], int) and video[k] > 0
                                          for k in ("width", "height"))
                    or video["file"] != f"{video['sha256']}.mp4" or not _intact(root, video["sha256"])):
                return None
        return data
    except (KeyError, TypeError, ValueError, DownloadError):
        pass  # A bad record must not suppress a fresh download.
    return None


def _prepare(entry: dict, stage: Path, number: int) -> tuple[Path, dict]:
    source = Path(entry["filepath"])
    if not source.is_absolute():
        source = stage / source
    if source.is_symlink() or source.resolve().parent != stage or not source.is_file():
        raise DownloadError("yt-dlp 未在临时目录中生成预期的视频。")
    output = stage / f"ready-{number}.mp4"
    media = make_mp4(source, output)
    digest = sha256_file(output)
    if not digest:
        raise DownloadError("无法校验输出文件。")
    metadata = {key: entry[key] for key in _FIELDS if key in entry}
    return output, {**metadata, **media, "sha256": digest, "file": f"{digest}.mp4"}


def download(url: str, directory: Path | None = None) -> dict:
    """Fetch one post (possibly multiple videos), or validate its previous download."""
    post = Post.parse(url)
    root = (directory or default_directory()).expanduser().resolve()
    sources = root / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    record = sources / f"{post.key}.json"
    # Serialize check + fetch for the same post, while allowing unrelated posts in parallel.
    with (sources / f".{post.post_id}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cached = _cached(root, record, post)
        if cached:
            return {**cached, "status": "duplicate", "record": str(record)}
        require_ffmpeg()
        with TemporaryDirectory(dir=root, prefix=".download-") as tmp:
            stage = Path(tmp)
            entries = _fetch(post, stage)
            prepared = [_prepare(entry, stage, i) for i, entry in enumerate(entries)]
            data = {
                "platform": "x", "source_url": post.url, "post_id": post.post_id,
                "video_position": post.video, "saved_at": datetime.now(timezone.utc).isoformat(),
                "videos": [video for _, video in prepared],
            }
            pending = stage / "source.json"
            pending.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            status = "duplicate"
            for output, video in prepared:
                if not _intact(root, video["sha256"]):
                    output.replace(root / video["file"])
                    status = "downloaded"
            # The record is the commit marker. Never cache an incomplete playlist.
            pending.replace(record)
            return {"status": status, "record": str(record), **data}


def download_many(urls: Iterable[str], directory: Path | None = None) -> Iterable[dict]:
    """Process inputs independently, with one result per input in the original order."""
    for index, url in enumerate(urls, 1):
        try:
            result = download(url, directory)
        except DownloadError as exc:
            result = {"status": "failed", "error": str(exc)}
        except subprocess.TimeoutExpired:
            result = {"status": "failed", "error": "下载或处理超时，请重试。"}
        except OSError as exc:
            result = {"status": "failed", "error": f"无法访问工具或素材目录（{exc.strerror}）。"}
        except (KeyError, TypeError, ValueError):
            result = {"status": "failed", "error": "无法解析 yt-dlp 或 ffprobe 的输出。"}
        yield {**result, "index": index}
