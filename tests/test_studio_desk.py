"""Round trips through the same service used by the browser and MCP."""

import io
import json
import re
import shutil
import subprocess
import sys
import threading
from http.client import HTTPConnection
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import pytest
from vagent import cli
from vagent.animation.board import Board, cast
from vagent.studio import commands, projects, subtitles, web
from vagent.studio.service import call


@pytest.fixture
def root(tmp_path):
    call(tmp_path, "create", dict(name="剧集", script="卷卷举起网兜。\n苍蝇飞走了。\n他愣住了。"))
    return tmp_path


def op(root, name, **args):
    return call(root, name, dict(project="剧集", **args))


def parent(root):
    a = op(root, "open")
    return dict(parent=a["version"], source=a["source"])


def test_version_chain_impact_undo_and_stale_edit(root):
    base = parent(root)
    original = (root / "剧集" / "storyboard.json").read_bytes()
    assert not (root / "剧集" / projects.FOLDER).exists()
    change = op(root, "edit", **base, shot="s002", patch=dict(depends=["s001"], position=[250, 130]))
    current = parent(root)
    assert current["parent"] == change["version"]
    assert not change["impact"]["rerender"]
    with pytest.raises(ValueError):
        op(root, "edit", **base, shot="s002", patch=dict(text="stale"))
    impact = op(root, "impact", shot="s001", patch=dict(frames=81, hold=8))
    assert impact["rerender"] == ["s001"] and impact["dependents"] == ["s002"]
    assert impact["retime"] == [dict(id="s002", shift=33), dict(id="s003", shift=33)]
    assert parent(root) == current
    rev = op(root, "edit", **current, shot="s001", patch=dict(frames=81, hold=8))
    assert rev["impact"] == impact
    op(root, "review", **parent(root), shot="s001", note="接触点需要复查")
    assert op(root, "open")["notes"][0]["shot"] == "s001"
    restored = op(root, "restore", **parent(root), target="base")
    assert restored["version"] not in ("base", change["version"], rev["version"])
    assert not op(root, "open")["notes"] and not op(root, "compare")["changed"]
    assert op(root, "open", version=rev["version"])["board"]["shots"][0]["frames"] == 81
    assert (root / "剧集" / "storyboard.json").read_bytes() == original


@pytest.mark.parametrize(
    "patch",
    [
        {"id": "p"},
        {"depends": ["s003"]},
        {"frames": 0},
        {"hold": 48},
        {"zoom": False},
        {"clip": "../x.mp4"},
        {"clip_audio": True},
        {"position": [-1, 0]},
        {"assets": 3},
    ],
)
def test_reject_invalid_edits(root, patch):
    with pytest.raises(ValueError):
        op(root, "edit", **parent(root), shot="s001", patch=patch)
    assert parent(root)["parent"] == "base"


def test_concurrent_save_and_changed_master(root):
    initial = parent(root)

    def edit(i):
        try:
            return op(root, "edit", **initial, shot="s002", patch=dict(hold=i))
        except ValueError:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(bool(x) for x in pool.map(edit, range(1, 5))) == 1
    path = root / "剧集" / "storyboard.json"
    path.write_text(path.read_text().replace("卷卷", "主人公"))
    assert parent(root)["parent"] == "base"
    for name in ("compare", "export", "render", "proposal"):
        with pytest.raises(ValueError, match="变更"):
            op(root, name, source=initial["source"], version="base")
    with pytest.raises(ValueError):
        op(root, "open", version="")


def test_old_animation_json_round_trip(tmp_path):
    raw = dict(
        format="vagent.animation/1",
        title="Bear",
        lang="en",
        animal="bear",
        voices={k: v.model_dump() for k, v in cast("en").items()},
        shots=[dict(text="Watch.", speaker="narrator", world="forest", action="talk", camera="wide")],
    )
    projects.save(tmp_path / "animation.json", raw)
    p = dict(project=".", lang="en")
    before = call(tmp_path, "open", p)
    assert projects.read(Path(call(tmp_path, "export", p)["native"])) == raw
    call(
        tmp_path,
        "edit",
        dict(
            **p,
            parent="base",
            source=before["source"],
            shot="s001",
            patch=dict(action="jump", camera="medium", frames=24),
        ),
    )
    result = call(tmp_path, "export", p)
    updated = Board.model_validate_json(Path(result["native"]).read_bytes())
    assert updated.shots[0].action == "jump" and updated.shots[0].camera == "wide"
    assert {v["field"] for v in result["deferred"]} == {"timing", "camera"}
    assert projects.read(Path(result["path"]))["board"]["shots"][0]["camera"] == "medium"
    assert projects.read(tmp_path / "animation.json") == raw


def test_security_and_legacy_cli(root, monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_env_file", lambda: pytest.fail("unexpected configuration access"))
    assert cli.main(["studio", "call", str(root), "library"]) == 0
    assert json.loads(capsys.readouterr().out)["projects"][0]["project"] == "剧集"
    for name in ["../", "/", "剧集/..", ".hidden"]:
        with pytest.raises(ValueError):
            call(root, "open", dict(project=name))
    for target in ["../bad", "剧集"]:
        with pytest.raises((ValueError, FileExistsError)):
            call(root, "create", dict(name=target, script="abc"))
    (root / "剧集" / projects.FOLDER).symlink_to(root, target_is_directory=True)
    with pytest.raises(ValueError):
        op(root, "open")


def test_mcp_wire_roundtrip(root):
    def request(method, n=None, **params):
        obj = dict(method=method, jsonrpc="2.0", params=params)
        if n is not None:
            obj["id"] = n
        return json.dumps(obj) + "\n"

    wire = [
        request("tools/list", 1),
        request("initialize", 2, protocolVersion="2025-06-18"),
        request("notifications/initialized"),
        request("tools/list", 3),
        request("tools/call", 4, name="open", arguments={"project": "剧集"}),
        request(
            "tools/call",
            5,
            name="submit",
            arguments={"project": "剧集", "spec": {}, "allow_remote": True},
        ),
        request("tools/call", 6, name="unknown"),
        "broken input\n",
        request("ping", 7),
    ]
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "vagent", "studio", "mcp", str(root)],
        input="".join(wire),
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    result = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["id"] for r in result] == [1, 2, 3, 4, 5, 6, None, 7]
    assert result[0]["error"]["code"] == -32002
    assert result[1]["result"]["protocolVersion"] == "2025-06-18"
    assert "edit" in {t["name"] for t in result[2]["result"]["tools"]}
    assert result[3]["result"]["structuredContent"]["board"]["title"] == "剧集"
    assert result[4]["result"]["isError"]
    assert result[5]["error"]["code"] == -32602 and result[6]["error"]["code"] == -32700


def test_subtitles_hold_and_replacement():
    board = dict(
        fps=24,
        shots=[
            dict(first=0, stop=24, frames=60, hold=12, clip_audio=False),
            dict(first=24, stop=48, frames=24, hold=0, clip_audio=True),
            dict(first=48, stop=72, frames=24, hold=0, clip_audio=False),
        ],
    )
    srt = "1\n00:00:00,200 --> 00:00:01,250\nfirst\n\n2\n00:00:01,500 --> 00:00:01,800\nsecond\n\n3\n00:00:02,100 --> 00:00:02,500\nthird"
    output = subtitles.retime(srt, board)
    assert "00:00:00,400 --> 00:00:02,000" in output
    assert "second" not in output and "00:00:03,600 --> 00:00:04,000" in output


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires local media tools")
def test_real_media_integration_and_trim(root):
    p = root / "剧集"
    source = p / "robot2_portrait.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=128x96:r=24:d=4",
            "-c:v",
            "libx264",
            str(source),
        ],
        check=True,
    )
    projects.save(
        p / "timeline.json",
        dict(
            duration=5,
            lang="zh",
            shots=[
                dict(id="s001", start=0, subs=[dict(start=1.28)]),
                dict(id="s002", start=2),
                dict(id="s003", start=3),
            ],
        ),
    )
    (p / "字幕_zh.srt").write_text("1\n00:00:00,280 --> 00:00:00,750\n卷卷\n")
    b = op(root, "open")["board"]
    assert b["trim"] == 1 and [s["first"] for s in b["shots"]] == [0, 24, 48]
    assert op(root, "render")["frames"] == 96
    op(root, "edit", **parent(root), shot="s001", patch=dict(frames=36, hold=12))
    result = op(root, "render")
    assert result["frames"] == 108 and result["reused"] == 2 and result["candidate"]
    assert "卷卷" in Path(result["caption"]).read_text()
    clip = p / "candidate.mp4"
    shutil.copy(source, clip)
    op(root, "edit", **parent(root), shot="s003", patch=dict(clip=clip.name))
    shutil.copy(Path(result["path"]), clip)
    with pytest.raises(ValueError, match="候选"):
        op(root, "review", **parent(root), shot="s003", note="changed")


def test_web_loopback_media_and_origin(root):
    with web.server(root) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def request(path, *, req=None, headers=None):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            conn.request(
                "GET" if req is None else "POST", path, json.dumps(req) if req else None, headers or {}
            )
            res = conn.getresponse()
            data = res.read()
            conn.close()
            return res.status, data

        try:
            status, doc = request("/")
            assert status == 200
            token = re.search(b'name="studio" content="([^"]+)"', doc)[1].decode()
            headers = {"Content-Type": "application/json", "X-Studio": token}
            req = dict(name="open", args=dict(project="剧集"))
            assert request("/api", req=req)[0] == 403
            assert (
                request("/api", req=req, headers={**headers, "Origin": "https://example.invalid"})[0]
                == 403
            )
            assert request("/api", req=req, headers=headers)[0] == 200
            assert request("/api", req=req, headers={**headers, "Host": "other.invalid"})[0] == 403
            assert request("/../storyboard.json")[0] == 404
            req = dict(name="export", args=dict(project="剧集"))
            status, data = request("/api", req=req, headers=headers)
            url = json.loads(data)["url"]
            status, data = request(url, headers={"Range": "bytes=0-12"})
            assert status == 206 and len(data) == 13
            assert request(url, headers={"Range": "bytes=99999999-"})[0] == 416
        finally:
            server.shutdown()
            thread.join()
