"""X import tests never contact X. The media test runs the actual download and mux tools."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from vagent import cli
from vagent.references import x
from vagent.references.media import DownloadError


@pytest.mark.parametrize("link", [
    "https://x.com.evil.invalid/person/status/45", "https://example.org/a/status/45",
    "https://name:pw@x.com/a/status/45", "file:///tmp/a.mp4", "--exec=cmd",
    "https://x.com/account", "https://x.com/a/status/4/video/0", "https://x.com/a/status/1/other",
])
def test_reject_unrelated_or_unsafe_urls(link):
    with pytest.raises(DownloadError):
        x.Post.parse(link)


def test_normalize_post_and_keep_video_positions_distinct():
    for link in ("http://mobile.twitter.com/Joe/status/77?s=20#fragment",
                 "https://www.x.com/i/web/status/77/", "https://x.com/i/status/77",
                 "https://twitter.com/statuses/77"):
        post = x.Post.parse(link)
        assert post.key == "77" and post.url.startswith("https://x.com/") and "?" not in post.url
    assert x.Post.parse("https://x.com/user/status/77/video/2").key == "77-video-2"


@pytest.fixture
def library(tmp_path, monkeypatch):
    """Fast media doubles for the collection, error and cache tests."""
    monkeypatch.setattr(cli, "load_env_file", lambda: pytest.fail("should not load secrets"))
    monkeypatch.setattr(x.config, "load", lambda: {"paths": {"references": str(tmp_path)}})
    monkeypatch.setattr(x, "require_ffmpeg", lambda: None)
    calls = []

    def fetch(post, stage):
        calls.append(post.key)
        if post.post_id == "404":
            raise DownloadError("missing")
        entries = []
        for n in ([post.video] if post.video else [1, 3]):
            path = stage / f"in-{n}.mkv"
            path.write_bytes(f"movie-{n}".encode())
            entries.append({"id": str(n), "filepath": str(path), "url": "sensitive"})
        return entries

    def convert(source, dest):
        shutil.copyfile(source, dest)
        return {"width": 320, "height": 240}

    monkeypatch.setattr(x, "_fetch", fetch)
    monkeypatch.setattr(x, "make_mp4", convert)
    return tmp_path / "x", calls


def test_batch_cli_partial_failure_aliases_and_shared_content(library, tmp_path, capsys):
    root, calls = library
    batch = tmp_path / "links.txt"
    batch.write_text("# skip\n\nhttps://twitter.com/b/status/1?tracking=private\n"
                     "https://x.com/b/status/404\ninvalid\nhttps://x.com/a/status/2\n"
                     "https://x.com/a/status/1/video/3\n", encoding="utf-8-sig")
    code = cli.main(["x", "download", "https://x.com/i/status/1", "--batch", str(batch), "--json"])
    raw = capsys.readouterr().out
    report = json.loads(raw)
    assert code == 1 and report["counts"] == {"downloaded": 1, "duplicate": 3, "failed": 2}
    assert "sensitive" not in raw and "tracking=" not in raw
    assert calls == ["1", "404", "2", "1-video-3"]
    assert len(list(root.glob("*.mp4"))) == 2
    assert len(list((root / "sources").glob("*.json"))) == 3
    assert not list(root.glob(".download-*"))
    assert [video["id"] for video in report["results"][-1]["videos"]] == ["3"]
    for row in report["results"]:
        if row["status"] == "failed":
            continue
        record = json.loads(Path(row["record"]).read_text())
        assert record["videos"] == row["videos"]
        for video in row["videos"]:
            assert hashlib.sha256((root / video["file"]).read_bytes()).hexdigest() == video["sha256"]


def test_stdin_and_empty_inputs(library, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("# a\nhttps://x.com/user/status/55\n"))
    assert cli.main(["x", "download", "--batch", "-"]) == 0
    assert "320×240" in capsys.readouterr().out
    assert cli.main(["x", "download"]) == 2
    assert cli.main(["x", "download", "--batch", str(library[0] / "missing.txt")]) == 2


def test_missing_or_damaged_files_trigger_repair(library):
    root, calls = library
    url = "https://x.com/a/status/42/video/1"
    assert x.download(url)["status"] == "downloaded"
    assert x.download(url)["status"] == "duplicate"
    path, = root.glob("*.mp4")
    path.write_bytes(b"broken!")
    assert x.download(url)["status"] == "downloaded"
    assert path.read_bytes() == b"movie-1"
    path.unlink()
    assert x.download(url)["status"] == "downloaded"
    assert calls == ["42-video-1"] * 3


def test_incomplete_source_record_repairs_and_continues(library, capsys):
    root, calls = library
    url = "https://x.com/a/status/45"
    record = Path(x.download(url)["record"])
    data = json.loads(record.read_text())
    del data["videos"][0]["width"]
    record.write_text(json.dumps(data))
    assert cli.main(["x", "download", url, "https://x.com/b/status/46"]) == 0
    assert calls == ["45", "45", "46"]
    assert json.loads(record.read_text())["videos"][0]["width"] == 320
    assert "https://x.com/b/status/46" in capsys.readouterr().out


def test_missing_dependency_leaves_no_media(tmp_path, monkeypatch):
    monkeypatch.setattr(x, "require_ffmpeg", lambda: None)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    row, = x.download_many(["https://x.com/a/status/45"], tmp_path)
    assert row["status"] == "failed" and "yt-dlp" in row["error"]
    assert not list(tmp_path.glob(".download-*"))
    assert not list(tmp_path.glob("sources/*.json"))


def test_partial_post_not_committed_or_skipped_on_retry(library, monkeypatch):
    root, calls = library
    url = "https://x.com/a/status/42"
    convert = x.make_mp4

    def fail_second(source, output):
        if source.name == "in-3.mkv":
            raise DownloadError("bad media")
        return convert(source, output)

    monkeypatch.setattr(x, "make_mp4", fail_second)
    with pytest.raises(DownloadError):
        x.download(url)
    assert not list(root.glob("*.mp4")) and not list(root.glob("sources/*.json"))
    assert not list(root.glob(".download-*"))
    monkeypatch.setattr(x, "make_mp4", convert)
    assert x.download(url)["status"] == "downloaded" and calls == ["42", "42"]


def test_url_selector_and_error_privacy(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(x, "_yt_dlp", lambda: "yt-dlp")
    monkeypatch.setattr(x, "require_ffmpeg", lambda: None)

    def run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, "", "ERROR 429 https://cdn.invalid/?token=secret")

    monkeypatch.setattr(subprocess, "run", run)
    urls = ["https://twitter.com/user/status/6/video/2?s=20", "https://x.com/user/status/6"]
    results = list(x.download_many(urls, tmp_path))
    assert all(r["status"] == "failed" and "secret" not in r["error"] for r in results)
    assert "--no-playlist" in calls[0] and "--yes-playlist" in calls[1]
    assert calls[0][-2:] == ["--", "https://x.com/user/status/6/video/2"]
    assert "--ignore-config" in calls[0] and "--enable-file-urls" not in calls[0]


def test_real_offline_best_video_mux_and_provenance(tmp_path, monkeypatch, capsys):
    for tool in ("yt-dlp", "ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            pytest.skip(f"{tool} needed for real media test")

    def sample(name, source, *args):
        path = tmp_path / name
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        source, "-t", "0.5", *args, str(path)], check=True)
        return path.as_uri()

    low = sample("low.mp4", "color=red:s=160x90", "-c:v", "libx264")
    high = sample("high.mp4", "color=blue:s=320x180", "-c:v", "libx264")
    audio = sample("a.m4a", "sine=frequency=400", "-c:a", "aac")
    fixtures = tmp_path / "info.json"
    # No webpage_url in fixture data. yt-dlp can retry the live URL if a fixture fails.
    url = "https://x.com/artist/status/123"
    meta = {"id": "987", "display_id": "123", "title": "离线视频", "uploader_id": "artist",
            "extractor": "twitter", "extractor_key": "Twitter", "timestamp": 1700000000,
            "formats": [
                {"format_id": "high", "url": high, "ext": "mp4", "width": 320,
                 "height": 180, "vcodec": "h264", "acodec": "none"},
                {"format_id": "low", "url": low, "ext": "mp4", "width": 160,
                 "height": 90, "vcodec": "h264", "acodec": "none"},
                {"format_id": "sound", "url": audio, "ext": "m4a", "vcodec": "none", "acodec": "aac"},
            ]}
    fixtures.write_text(json.dumps(meta))
    real_run = subprocess.run
    calls = []

    def offline(cmd, **kwargs):
        if Path(cmd[0]).name == "yt-dlp":
            assert cmd[-2:] == ["--", url]
            calls.append(cmd)
            cmd = [*cmd[:-2], "--enable-file-urls", "--no-clean-info-json", "--load-info-json", str(fixtures)]
        result = real_run(cmd, **kwargs)
        if Path(cmd[0]).name == "yt-dlp" and result.returncode:
            pytest.fail(result.stderr[:1000])
        return result

    monkeypatch.setattr(subprocess, "run", offline)
    out = tmp_path / "素材 库"
    argv = ["x", "download", url + "?s=20", "--out", str(out), "--json"]
    assert cli.main(argv) == 0
    result = json.loads(capsys.readouterr().out)["results"][0]
    video, = result["videos"]
    assert result["source_url"] == url and result["post_id"] == "123"
    assert video["id"] == "987" and video["uploader_id"] == "artist" and video["title"] == "离线视频"
    assert (video["width"], video["height"], video["format_id"]) == (320, 180, "high+sound")
    assert (video["video_codec"], video["audio_codec"], video["conversion"]) == ("h264", "aac", "copy")
    movie = out / video["file"]
    assert movie.read_bytes()[4:8] == b"ftyp"
    real_run(["ffmpeg", "-v", "error", "-xerror", "-i", str(movie), "-f", "null", "-"], check=True)
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["counts"]["duplicate"] == 1
    assert len(calls) == 1

    # Mixed playlist: audio-only, silent, audio in a smaller mux, and muxed-only.
    silent = {**meta, "id": "988", "formats": [meta["formats"][1]]}
    mux = sample("mux.mp4", "color=red:s=160x90", "-f", "lavfi", "-i",
                 "sine=duration=0.5", "-shortest", "-c:v", "libx264", "-c:a", "aac")
    mux_format = {**meta["formats"][1], "url": mux, "acodec": "aac", "format_id": "mux"}
    mixed = {**meta, "id": "989", "formats": [meta["formats"][0], mux_format]}
    single = {**meta, "id": "990", "formats": [mux_format]}
    fixtures.write_text(json.dumps({**{key: meta[key] for key in (
        "extractor", "extractor_key", "title")},
        "id": "123", "_type": "playlist", "entries": [meta, silent, mixed, single]}))
    playlist_dir = tmp_path / "playlist"
    items = x.download(url, playlist_dir)["videos"]
    assert [v["id"] for v in items] == ["987", "988", "989", "990"]
    assert items[1]["audio_codec"] is None and items[1]["width"] == 160
    assert items[2]["audio_codec"] == "aac" and items[2]["width"] == 320
    assert items[3]["audio_codec"] == "aac" and items[3]["width"] == 160
    assert len(list(playlist_dir.glob("*.mp4"))) == len({v["sha256"] for v in items})
