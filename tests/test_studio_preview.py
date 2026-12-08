"""Tests for Vagent Studio local Remotion-style browser timeline previewer."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

from robotfilm.studio import ENGINE_DIR, build_studio_bundle, create_studio_server


def _make_sample_episode(tmp_path: Path) -> Path:
    ep = tmp_path / "ep_demo"
    (ep / "robot2").mkdir(parents=True)
    tl = {
        "duration": 10.0,
        "lang": "zh",
        "cover": {"title": "BTC 量子逃生舱", "subtitle": ""},
        "shots": [
            {
                "id": 1,
                "act": "开场",
                "start": 0.0,
                "end": 4.0,
                "narration": "10位比特币开发者提出新密码学升级方案。",
                "highlight": ["比特币开发者"],
                "subs": [{"text": "10位比特币开发者提出新密码学升级方案", "start": 0.2, "end": 3.8}],
            },
            {
                "id": 2,
                "act": "逃生舱",
                "start": 4.0,
                "end": 10.0,
                "narration": "两套安全锁保护比特币，随时可切换量子逃生通道。",
                "highlight": ["量子逃生通道"],
                "subs": [{"text": "随时可切换量子逃生通道", "start": 4.2, "end": 9.8}],
            },
        ],
    }
    (ep / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False), encoding="utf-8")
    (ep / "robot2" / "beats.py").write_text(
        'THREE3D_WORLD_THEME = "quantum_vault"\n'
        'THREE3D_LAYOUT_MODES = True\n'
        'BEATS = {1: {"pose": "stand", "mood": "clarity", "layout_mode": "editorial"}, '
        '2: {"pose": "explain", "mood": "engaged", "layout_mode": "sky_stage"}}\n',
        encoding="utf-8",
    )
    return ep


def test_build_studio_bundle_generates_plan_meta_and_auto_sky(tmp_path: Path):
    ep = _make_sample_episode(tmp_path)
    bundle = build_studio_bundle(ep, lang="zh", fps=30)
    meta = bundle["meta"]
    assert meta["title"] == "BTC 量子逃生舱"
    assert meta["world_theme"] == "quantum_vault"
    assert meta["duration"] == 10.0
    assert meta["total_frames"] == 300
    assert meta["has_sky_html"] is True
    assert len(meta["shots"]) == 2
    assert meta["shots"][0]["layout_mode"] == "editorial"
    assert meta["shots"][1]["layout_mode"] == "sky_stage"
    assert bundle["speech_plan"]["world_theme"] == "quantum_vault"
    assert (ENGINE_DIR / "studio.html").is_file()
    assert "params.get('preview') === '1'" in (ENGINE_DIR / "index.html").read_text(encoding="utf-8")


def test_studio_server_serves_ui_api_sky_kit_and_hot_reload(tmp_path: Path):
    ep = _make_sample_episode(tmp_path)
    server, _ = create_studio_server(ep, lang="zh", host="127.0.0.1", port=0, fps=30)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        opener = build_opener(ProxyHandler({}))
        base = f"http://127.0.0.1:{port}"
        html = opener.open(f"{base}/studio").read().decode("utf-8")
        assert "VAGENT STUDIO" in html
        assert "window.__studioSeek" in html

        meta = json.loads(opener.open(f"{base}/api/meta.json").read().decode("utf-8"))
        assert meta["episode"] == "ep_demo"
        assert meta["world_theme"] == "quantum_vault"

        plan = json.loads(opener.open(f"{base}/api/speech_plan.json").read().decode("utf-8"))
        assert len(plan["shots"]) == 2

        sky_html = opener.open(f"{base}/sky/index.html").read().decode("utf-8")
        assert "window.__seek" in sky_html

        kit_js = opener.open(f"{base}/kit/hf-motion-kit.js").read().decode("utf-8")
        assert "mountLottie" in kit_js

        # Hot reload via POST /api/reload reflects beats.py changes immediately
        (ep / "robot2" / "beats.py").write_text(
            'THREE3D_WORLD_THEME = "macro_warroom"\n'
            'THREE3D_LAYOUT_MODES = True\n'
            'BEATS = {1: {"pose": "stand", "mood": "clarity", "layout_mode": "editorial"}, '
            '2: {"pose": "explain", "mood": "engaged", "layout_mode": "sky_stage"}}\n',
            encoding="utf-8",
        )
        req = Request(f"{base}/api/reload", method="POST")
        reloaded = json.loads(opener.open(req).read().decode("utf-8"))
        assert reloaded["world_theme"] == "macro_warroom"
    finally:
        server.shutdown()
        server.server_close()
