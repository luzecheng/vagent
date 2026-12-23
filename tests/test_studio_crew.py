"""Read-only local model contracts. No daemon, weights, or external services required."""

import base64
import io
import json
import sys

from PIL import Image
import pytest

from vagent.studio import crew


def _frame(color="navy"):
    stream = io.BytesIO()
    Image.new("RGB", (128, 80), color).save(stream, "JPEG", comment=b"private location")
    return base64.b64encode(stream.getvalue()).decode()


def _context(*versions):
    samples = [dict(shot="a", frame=i, version=v) for i, v in enumerate(versions)]
    return dict(
        title="纸船",
        goal="交代画外人的去向",
        tools=["保留原版", "本地剪辑"],
        fps=24,
        shots=[
            dict(id="a", text="船顺溪而下", frames=48, hold=1, zoom=1.0, clip="private"),
            dict(id="b", frames=24),
        ],
        images=[_frame("blue" if version == "candidate" else "navy") for version in versions],
        evidence=dict(kind="cut", samples=samples, issues=[dict(shot="a", code="dark", path="private")]),
        handoff={
            "director": dict(summary="保留溪流", findings=[], patches=[]),
            "editor": dict(summary="private"),
        },
        memory={
            "a": [
                dict(id="one", verdict="accepted", patch=dict(hold=4, clip="private"), reason="private")
            ]
        },
        adapter="private",
        model="private",
        user="private",
    )


def _answer(**kwargs):
    return dict({"summary": "保留上游景物", "findings": [], "patches": []}, **kwargs)


def _judgment(choice="candidate"):
    return dict(
        choice=choice,
        reason="原版溪流更长",
        tradeoff="船较小",
        scores={"goal": 4, "story": 3, "composition": 4, "rhythm": 5},
    )


def _proposal(**values):
    return dict(shot="a", patch=values, reason="保留空间")


@pytest.fixture
def local(monkeypatch):
    requests = []
    monkeypatch.delenv("VAGENT_CREW_ADAPTER", raising=False)
    monkeypatch.setattr(crew, "_backend", lambda: None)

    def install(answer):
        def fake(route, body):
            assert route == "/api/chat"
            requests.append(body)
            return dict(done=True, message=dict(content=json.dumps(answer)))

        monkeypatch.setattr(crew, "_request", fake)
        return requests

    return install


def test_local_roles_only_share_necessary_context(local):
    requests = local(_answer())
    for role in ("director", "critic", "editor", "verifier"):
        result = crew.consult(role, _context("original", "original"))
        req = requests[-1]
        assert req["model"] == "qwen3-vl:2b-instruct" and req["stream"] is False
        assert result["backend"] == "ollama:" + req["model"] and result["judgment"] is None
        prompt, user = req["messages"]
        assert prompt["role"] == "system" and user["role"] == "user"
        assert "private" not in user["content"]
        data = json.loads(user["content"])
        assert data["goal"] and data["tools"] and "images" not in data
        if role in ("critic", "verifier"):
            assert "memory" not in data and "handoff" not in data
            assert [s["version"] for s in data["evidence"]["samples"]] == ["original", "original"]
            assert result["image_count"] == 2 and len(user["images"]) == 1
            raw = base64.b64decode(user["images"][0])
            assert b"private" not in raw
            with Image.open(io.BytesIO(raw)) as sheet:
                assert sheet.width >= 256 and sheet.height == 110
            assert (
                "candidate"
                not in req["format"]["properties"]["judgment"]["properties"]["choice"]["enum"]
            )
        else:
            assert result["image_count"] == 0 and "images" not in user
            assert data["memory"]["a"][0]["patch"] == {"hold": 4}
            if role == "editor":
                assert set(data["handoff"]) == {"director"}
            else:
                assert "handoff" not in data
    assert len({r["messages"][0]["content"] for r in requests}) == 4


@pytest.mark.parametrize(
    "role,versions,choice,expected",
    [
        ("critic", ("original",), "original", True),
        ("critic", ("original",), "candidate", False),
        ("verifier", ("original",), "original", True),
        ("verifier", ("original", "candidate"), "candidate", True),
        ("verifier", ("original", "candidate"), "abstain", True),
        ("verifier", ("original", "candidate"), "revise", True),
        ("verifier", ("candidate",), "candidate", False),
        ("verifier", ("unknown",), "original", False),
        ("verifier", (), "candidate", False),
        ("editor", ("original", "candidate"), "candidate", False),
    ],
)
def test_visual_judgment_needs_relevant_evidence(local, role, versions, choice, expected):
    judgment = _judgment(choice)
    local(_answer(judgment=judgment))
    result = crew.consult(role, _context(*versions))
    assert result["judgment"] == (judgment if expected else None)


def test_no_quality_scores_inferred(local):
    context = _context("original", "candidate")
    for changes in [
        dict(choice="accept"),
        dict(scores={"story": 2}),
        dict(tradeoff=""),
        dict(tradeoff=_judgment()["reason"]),
        dict(scores=dict(_judgment()["scores"], goal=True)),
        dict(scores=dict(_judgment()["scores"], goal=6)),
    ]:
        local(_answer(judgment=dict(_judgment(), **changes)))
        assert crew.consult("verifier", context)["judgment"] is None
    context["evidence"]["samples"][1]["shot"] = "b"
    local(_answer(judgment=_judgment()))
    assert crew.consult("verifier", context)["judgment"] is None


def test_identical_pixels_cannot_support_a_preference(local):
    context = _context("original", "candidate")
    context["images"][1] = context["images"][0]
    for choice in ("original", "candidate", "abstain"):
        judgment = _judgment(choice)
        requests = local(_answer(judgment=judgment))
        result = crew.consult("verifier", context)
        assert result["judgment"] == (judgment if choice == "abstain" else None)
        schema = requests[-1]["format"]["properties"]["judgment"]
        assert schema["properties"]["choice"]["enum"] == ["abstain"]
    assert "identical_samples" not in context["evidence"]


def test_sheet_labels_use_real_frame_and_version(monkeypatch, local):
    labels = []
    draw = crew.ImageDraw.ImageDraw.text

    def capture(self, point, label, **kwargs):
        labels.append(label)
        return draw(self, point, label, **kwargs)

    monkeypatch.setattr(crew.ImageDraw.ImageDraw, "text", capture)
    local(_answer())
    context = _context("original", "candidate")
    for row, frame in zip(context["evidence"]["samples"], (95, 117)):
        row["frame"] = frame
    crew.consult("verifier", context)
    assert labels == ["ORIGINAL   frame 95", "CANDIDATE   frame 117"]


def test_cli_protocol_isolated_and_explicit(monkeypatch, tmp_path):
    monkeypatch.setenv("VAGENT_CREW_ADAPTER", "relative --unsafe")
    assert not crew.available()
    with pytest.raises(ValueError):
        crew.consult("director", _context())
    script = tmp_path / "local adapter"
    script.write_text(
        f"""#!{sys.executable}
import os, sys, json
payload=json.load(sys.stdin)
assert len(sys.argv)==1 and os.getcwd()==os.path.realpath(os.environ["HOME"])
assert "VAGENT_CREW_ADAPTER" not in os.environ
assert payload["role"]=="verifier" and payload["instructions"]
assert "judgment" in payload["schema"]["properties"]
assert len(payload["context"]["images"])==2
print(json.dumps({_answer(judgment=_judgment())!r}))
"""
    )
    script.chmod(0o700)
    monkeypatch.setenv("VAGENT_CREW_ADAPTER", str(script))
    assert crew.available()
    result = crew.consult("verifier", _context("original", "candidate"))
    assert result["backend"] == "adapter" and result["judgment"] == _judgment()
    script.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(10)\n")
    monkeypatch.setattr(crew, "_TIMEOUT", 0.1)
    with pytest.raises(ValueError, match="超时"):
        crew.consult("editor", _context())


def test_patches_bounded_by_shot_and_role(local):
    edit = _proposal(hold=8, frames=55, pan_x=0.25, pan_y=-0.4, zoom=1.2, action="回头")
    local(_answer(patches=[edit]))
    for role in ("editor", "director"):
        assert crew.consult(role, _context())["patches"] == [edit]
    for role in ("critic", "verifier"):
        with pytest.raises(ValueError):
            crew.consult(role, _context("original"))
    for bad in [
        _answer(patches=[dict(edit, shot="missing")]),
        _answer(patches=[edit, edit]),
        _answer(patches=[edit] * 4),
        _answer(findings=[dict(shot="missing", message="错")]),
        _answer(command="unexpected"),
        _answer(summary=42),
        _answer(findings=""),
    ]:
        local(bad)
        with pytest.raises(ValueError):
            crew.consult("editor", _context())


@pytest.mark.parametrize(
    "patch",
    [
        {},
        {"text": "rewrite"},
        {"command": "unexpected"},
        {"clip": "other.mp4"},
        {"frames": 58},
        {"hold": -1},
        {"hold": 14},
        {"frames": False},
        {"zoom": 1.26},
        {"pan_x": -0.41},
        {"pan_y": True},
        {"camera": "a" * 161},
        {"action": " "},
        {"zoom": float("nan")},
    ],
)
def test_no_unapproved_or_out_of_range_edits(local, patch):
    local(_answer(patches=[_proposal(**patch)]))
    with pytest.raises(ValueError):
        crew.consult("editor", _context())


def test_malformed_context_rejected_before_inference(local):
    requests = local(_answer())
    for context in [
        dict(_context(), shots=[]),
        dict(_context(), fps=False),
        dict(_context(), shots=[dict(id="a", frames=24)] * 2),
        dict(_context("original"), images=["invalid"]),
        dict(_context("original"), evidence={}),
        _context(*(["original"] * 7)),
    ]:
        with pytest.raises(ValueError):
            crew.consult("critic", context)
    assert not requests


def test_local_discovery_rejects_remote_models_and_redirects(monkeypatch):
    monkeypatch.delenv("VAGENT_CREW_ADAPTER", raising=False)
    model = dict(name="qwen3-vl:2b-instruct", details={"format": "gguf"})

    class Loopback:
        status = 200

        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 11434) and timeout <= 2

        def request(self, method, route, payload, headers):
            assert (method, route, payload) == ("GET", "/api/tags", None)

        def getresponse(self):
            return self

        def read(self, n):
            return json.dumps({"models": [model]}).encode()

        def close(self):
            pass

    monkeypatch.setattr(crew.http.client, "HTTPConnection", Loopback)
    assert crew.available()
    model.update(remote_host="remote")
    assert not crew.available()
    model.pop("remote_host")
    Loopback.status = 302
    assert not crew.available()


@pytest.mark.parametrize("raw", [b'{"a":1,"a":2}', b"[]", b"{} extra", b" " * 65536 + b"{}"])
def test_reject_corrupt_and_oversized_replies(raw):
    with pytest.raises(ValueError):
        crew._load(raw)
