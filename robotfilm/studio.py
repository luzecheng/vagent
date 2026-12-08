"""Vagent Studio: lightweight local Remotion-Studio-inspired browser timeline previewer.

Serves the real Three.js 3D Robot + 3D World Stage + live HTML5/GSAP/Lottie Sky Stage
+ Moving-Pill subtitle preview + real voiceover audio with instant timeline scrubbing,
frame-by-frame stepping, shot inspector, and hot-reload.

Usage:
    .venv/bin/vagent studio preview output/2026-12-08_比特币量子逃生舱 --lang zh
    .venv/bin/python -m robotfilm.studio output/2026-12-08_比特币量子逃生舱 --port 4188
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import mimetypes
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .hf_sky_stage import build_hf_sky_html
from .speech_driver import build_speech_plan

REPO_ROOT = Path(__file__).resolve().parent.parent
THREE_ROOT = REPO_ROOT / "three_robot"
ENGINE_DIR = THREE_ROOT / "engine"
NODE_MODULES_DIR = THREE_ROOT / "node_modules"
KIT_DIR = REPO_ROOT / "grace" / "kit"

_MIME = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".mp4": "video/mp4",
    ".glb": "model/gltf-binary",
}


def _load_beats_module(folder: Path) -> Any:
    beats_path = folder / "robot2" / "beats.py"
    if not beats_path.is_file():
        return None
    mod = importlib.util.module_from_spec(
        importlib.util.spec_from_loader("_vagent_studio_beats", loader=None)
    )
    mod.__file__ = str(beats_path)
    try:
        src = beats_path.read_text(encoding="utf-8")
        exec(compile(src, str(beats_path), "exec"), mod.__dict__)
        return mod
    except Exception:
        return None


def _resolve_sky_html_path(folder: Path, lang: str, beats_mod: Any, explicit_sky: Path | None) -> Path | None:
    if explicit_sky is not None:
        p = Path(explicit_sky).expanduser()
        if not p.is_absolute():
            p = (folder / p) if (folder / p).is_file() else p.resolve()
        if p.is_file():
            return p.resolve()
    raw = getattr(beats_mod, "SKY_OVERLAY", None) or getattr(beats_mod, "MANIM_SKY_OVERLAY", None)
    if isinstance(raw, dict):
        sp = raw.get(lang) or raw.get("default") or raw
        if isinstance(sp, dict):
            ref = sp.get("html") or (sp.get("script") if str(sp.get("script") or "").endswith((".html", ".htm")) else None)
            if ref:
                cand = Path(str(ref))
                if not cand.is_absolute():
                    cand = folder / cand
                if cand.is_file():
                    return cand.resolve()
    for rel in (
        f"robot2/hf_sky_{lang}.html",
        f"robot2/sky_{lang}.html",
        f"robot2/hf_sky/sky_{lang}/auto_hf_sky_{lang}.html",
    ):
        cand = folder / rel
        if cand.is_file():
            return cand.resolve()
    return None


def build_studio_bundle(
    folder: Path,
    *,
    lang: str = "zh",
    fps: int = 30,
    explicit_sky_html: Path | None = None,
    auto_sky_fallback: bool = True,
) -> dict[str, Any]:
    """Compile live episode metadata, Three.js speech_plan, voice path, and HTML sky stage."""
    ep = Path(folder).resolve()
    if not ep.is_dir():
        raise FileNotFoundError(f"Episode folder not found: {ep}")

    tag = "" if lang == "zh" else f"_{lang}"
    tl_path = ep / f"timeline{tag}.json"
    sb_path = ep / "storyboard.json"
    timeline: dict[str, Any] = {}
    storyboard: dict[str, Any] | None = None

    if sb_path.is_file():
        storyboard = json.loads(sb_path.read_text(encoding="utf-8"))

    if tl_path.is_file():
        timeline = json.loads(tl_path.read_text(encoding="utf-8"))
    elif storyboard and storyboard.get("shots"):
        # Allow previewing a scaffolded episode even BEFORE TTS finishes (estimated timings!)
        t_cur = 0.0
        est_shots = []
        for idx, sh in enumerate(storyboard["shots"]):
            nar = str(sh.get("narration_en" if lang == "en" else "narration") or "")
            dur = max(2.2, min(8.0, len(nar) / (11.0 if lang == "en" else 4.2)))
            est_shots.append({
                "id": int(sh.get("id", idx + 1)),
                "act": sh.get("act") or f"Act {idx + 1}",
                "narration": nar,
                "start": round(t_cur, 3),
                "end": round(t_cur + dur, 3),
                "highlight": sh.get("highlight_en" if lang == "en" else "highlight") or [],
                "quote": sh.get("quote_en" if lang == "en" else "quote") or "",
                "subs": [{"text": nar, "start": round(t_cur + 0.1, 3), "end": round(t_cur + dur - 0.1, 3)}],
            })
            t_cur += dur
        cov_title = str(storyboard.get("cover_title_en" if lang == "en" else "cover_title") or storyboard.get("title") or ep.name)
        timeline = {
            "duration": round(t_cur, 3),
            "lang": lang,
            "cover": {"title": cov_title, "subtitle": ""},
            "shots": est_shots,
        }
    else:
        raise FileNotFoundError(f"Neither {tl_path.name} nor storyboard.json found in {ep}")

    beats_mod = _load_beats_module(ep)
    voice_path = ep / "build" / f"voice{tag}.wav"
    if not voice_path.is_file():
        voice_path = None

    sky_html_path = _resolve_sky_html_path(ep, lang, beats_mod, explicit_sky_html)
    plan = build_speech_plan(
        voice_path,
        timeline,
        beats_mod,
        fps=int(fps),
        width=1080,
        height=1920,
        has_sky_overlay=True,
        episode_folder=ep,
        fast_hook=bool(getattr(beats_mod, "FAST_HOOK", True)) if beats_mod is not None else True,
    )
    world_theme = str(plan.get("world_theme") or "midnight_forest")

    sky_html_inline: str | None = None
    sky_source = "none"
    if sky_html_path is not None:
        sky_source = str(sky_html_path.name)
    elif auto_sky_fallback and timeline.get("shots"):
        sky_html_inline = build_hf_sky_html(
            timeline,
            storyboard,
            lang,
            width=1000,
            height=600,
            transition_style="hybrid",
            world_theme=world_theme,
        )
        sky_source = "auto_hf_preview"

    shots_meta = []
    plan_shots_by_id = {int(s["id"]): s for s in (plan.get("shots") or [])}
    for idx, sh in enumerate(timeline.get("shots") or []):
        sid = int(sh.get("id", idx + 1))
        ps = plan_shots_by_id.get(sid) or {}
        shots_meta.append({
            "id": sid,
            "act": str(sh.get("act") or f"Shot {sid}"),
            "start": float(sh.get("start", 0.0)),
            "end": float(sh.get("end", 0.0)),
            "narration": str(sh.get("narration") or ""),
            "layout_mode": str(ps.get("layout_mode") or "sky_stage"),
            "mood": str(ps.get("mood") or "clarity"),
            "archetype": str(ps.get("archetype") or "explain"),
            "subs": list(sh.get("subs") or []),
            "highlight": list(sh.get("highlight") or []),
        })

    duration = float(plan.get("duration") or timeline.get("duration") or 10.0)
    title = str((timeline.get("cover") or {}).get("title") or ep.name)
    meta = {
        "episode": ep.name,
        "title": title,
        "lang": lang,
        "duration": round(duration, 3),
        "fps": int(fps),
        "total_frames": max(1, int(round(duration * int(fps)))),
        "world_theme": world_theme,
        "has_sky_html": bool(sky_html_path is not None or sky_html_inline is not None),
        "sky_source": sky_source,
        "has_voice": voice_path is not None,
        "layout_segments": list(plan.get("layout_segments") or []),
        "shots": shots_meta,
    }
    return {
        "episode_dir": ep,
        "meta": meta,
        "speech_plan": plan,
        "voice_path": voice_path,
        "sky_html_path": sky_html_path,
        "sky_html_inline": sky_html_inline,
    }


def _safe_under(root: Path, rel: str) -> Path | None:
    clean = rel.lstrip("/")
    cand = (root / clean).resolve()
    try:
        cand.relative_to(root.resolve())
    except ValueError:
        return None
    return cand if cand.is_file() else None


def create_studio_server(
    folder: Path,
    *,
    lang: str = "zh",
    host: str = "127.0.0.1",
    port: int = 4188,
    fps: int = 30,
    explicit_sky_html: Path | None = None,
    auto_sky_fallback: bool = True,
) -> tuple[ThreadingHTTPServer, dict[str, Any]]:
    """Create a configured local ``ThreadingHTTPServer`` serving Vagent Studio."""
    state_lock = threading.Lock()
    state: dict[str, Any] = build_studio_bundle(
        folder,
        lang=lang,
        fps=fps,
        explicit_sky_html=explicit_sky_html,
        auto_sky_fallback=auto_sky_fallback,
    )

    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # pragma: no cover
            pass

        def _send_bytes(self, data: bytes, ctype: str, status: int = HTTPStatus.OK) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _send_file(self, path: Path) -> None:
            ext = path.suffix.lower()
            ctype = _MIME.get(ext) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
            data = path.read_bytes()
            # Support HTTP Range requests for smooth HTML5 <audio> scrubbing
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                try:
                    spec = rng.split("=", 1)[1].split(",", 1)[0].strip()
                    a_s, b_s = spec.split("-", 1)
                    total = len(data)
                    start = int(a_s) if a_s else 0
                    end = int(b_s) if b_s else total - 1
                    start = max(0, min(start, total - 1))
                    end = max(start, min(end, total - 1))
                    chunk = data[start : end + 1]
                    self.send_response(HTTPStatus.PARTIAL_CONTENT)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(len(chunk)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(chunk)
                    return
                except Exception:
                    pass
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/reload":
                self._handle_reload()
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def _handle_reload(self) -> None:
            try:
                fresh = build_studio_bundle(
                    folder,
                    lang=lang,
                    fps=fps,
                    explicit_sky_html=explicit_sky_html,
                    auto_sky_fallback=auto_sky_fallback,
                )
                with state_lock:
                    state.clear()
                    state.update(fresh)
                payload = json.dumps(fresh["meta"], ensure_ascii=False).encode("utf-8")
                self._send_bytes(payload, "application/json; charset=utf-8")
            except Exception as exc:
                err = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
                self._send_bytes(err, "application/json; charset=utf-8", status=HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = unquote(parsed.path or "/")

            if path in {"/", "/studio", "/studio.html"}:
                studio_html = ENGINE_DIR / "studio.html"
                if studio_html.is_file():
                    self._send_file(studio_html)
                    return
                self.send_error(HTTPStatus.NOT_FOUND, "studio.html not found")
                return

            if path == "/api/reload":
                self._handle_reload()
                return

            with state_lock:
                cur = dict(state)

            if path == "/api/meta.json":
                self._send_bytes(json.dumps(cur["meta"], ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/speech_plan.json":
                self._send_bytes(json.dumps(cur["speech_plan"], ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/voice.wav":
                vp = cur.get("voice_path")
                if vp and Path(vp).is_file():
                    self._send_file(Path(vp))
                    return
                self.send_error(HTTPStatus.NOT_FOUND, "voice.wav not found")
                return

            if path == "/__custom_robot.glb":
                glb = cur["speech_plan"].get("glb_model")
                if glb and Path(glb).is_file():
                    self._send_file(Path(glb))
                    return
                self.send_error(HTTPStatus.NOT_FOUND)
                return

            if path in {"/sky", "/sky/", "/sky/index.html"}:
                sp = cur.get("sky_html_path")
                if sp and Path(sp).is_file():
                    self._send_file(Path(sp))
                    return
                if cur.get("sky_html_inline"):
                    self._send_bytes(cur["sky_html_inline"].encode("utf-8"), "text/html; charset=utf-8")
                    return
                self.send_error(HTTPStatus.NOT_FOUND, "no HTML sky stage")
                return

            if path.startswith("/engine/"):
                f = _safe_under(ENGINE_DIR, path[len("/engine/"):])
                if f:
                    self._send_file(f)
                    return

            if path.startswith("/node_modules/"):
                f = _safe_under(NODE_MODULES_DIR, path[len("/node_modules/"):])
                if f:
                    self._send_file(f)
                    return

            if path.startswith("/kit/"):
                f = _safe_under(KIT_DIR, path[len("/kit/"):])
                if f:
                    self._send_file(f)
                    return

            if path.startswith("/sky/"):
                sp = cur.get("sky_html_path")
                if sp:
                    f = _safe_under(Path(sp).parent, path[len("/sky/"):])
                    if f:
                        self._send_file(f)
                        return

            self.send_error(HTTPStatus.NOT_FOUND)

    server = ThreadingHTTPServer((host, int(port)), StudioHandler)
    return server, state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vagent-studio", description="Vagent Studio local browser timeline previewer")
    parser.add_argument("folder", type=Path, help="episode directory (e.g. output/2026-12-08_比特币量子逃生舱)")
    parser.add_argument("--lang", choices=["zh", "en"], default="zh")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4188)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--sky-html", type=Path, default=None, help="optional custom HTML5 sky file to overlay")
    parser.add_argument("--no-auto-sky", action="store_true", help="disable auto HFKit preview when no bespoke HTML sky exists")
    parser.add_argument("--no-open", action="store_true", help="do not auto-open default browser")
    args = parser.parse_args(argv)

    server, state = create_studio_server(
        args.folder,
        lang=args.lang,
        host=args.host,
        port=args.port,
        fps=args.fps,
        explicit_sky_html=args.sky_html,
        auto_sky_fallback=not args.no_auto_sky,
    )
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}/studio"
    meta = state["meta"]
    print(f"Vagent Studio ready: {url}", flush=True)
    print(
        f"  Episode: {meta['episode']} ({meta['lang']}) | {meta['duration']:.2f}s @ {meta['fps']}fps | "
        f"Theme: {meta['world_theme']} | Sky: {meta['sky_source']} | Audio: {'on' if meta['has_voice'] else 'off'}",
        flush=True,
    )
    print("  Keys: Space Play/Pause | Left/Right ±1 frame | [ / ] Prev/Next shot | G Safe Grid | M Mute | R Reload", flush=True)
    if not args.no_open:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
