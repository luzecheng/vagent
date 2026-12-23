"""Loopback-only Studio. Serve registered media handles, never a directory tree."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import secrets
import threading

from . import projects as pr
from .service import call

UI = Path(__file__).with_name("ui")
MEDIA = pr.EXTENSIONS | {".wav", ".jpg", ".jpeg", ".png", ".webp", ".mp3", ".aac", ".m4a", ".json"}


def server(root, port=0):
    root = Path(root).resolve(strict=True)
    token = secrets.token_urlsafe(32)
    registry = {}
    mutex = threading.RLock()

    def register(path):
        if not path.is_relative_to(root) or path.suffix.lower() not in MEDIA:
            return ""
        name = str(path.relative_to(root))
        if not pr.safe(root, name).is_file():
            return ""
        with mutex:
            key = pr.fingerprint([token, name])
            registry[key] = name
        return "/media/" + key

    def action(name, a):
        result = call(root, name, a)
        if name == "open" and result["board"]["video"]:
            result["url"] = register(root / a["project"] / result["board"]["video"])
        if name == "assets":
            for asset in result["assets"]:
                if asset.get("preview") and asset.get("origin") == "project":
                    asset["url"] = register(root / asset["preview"])
        if name in ("cycle","evolve") and result.get("original_path"):
            result["original_url"] = register(Path(result["original_path"]))
        if name in (
            "evolve",
            "cycle",
            "frames",
            "render",
            "preview",
            "animatic",
            "export",
            "submit",
            "status",
            "resume",
        ) and result.get("path"):
            result["url"] = register(Path(result["path"]))
        return result

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def headers_ok(self):
            host = f"127.0.0.1:{self.server.server_port}"
            return (
                self.headers.get("Host") == host
                and self.headers.get("Origin", "http://" + host) == "http://" + host
                and self.headers.get("Sec-Fetch-Site") not in ("cross-site", "same-site")
            )

        def begin(self, ctype, size, status=200):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            )

        def send(self, data, ctype="application/json", status=200):
            self.begin(ctype, len(data), status)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def do_POST(self):
            if (
                self.path != "/api"
                or not self.headers_ok()
                or self.headers.get("X-Studio") != token
                or self.headers.get_content_type() != "application/json"
            ):
                return self.send_error(403)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1024 * 1024:
                    return self.send_error(413)
                req = json.loads(self.rfile.read(length))
                if not isinstance(req, dict):
                    raise ValueError("无效操作")
                result = action(req["name"], req.get("args", {}))
                self.send(json.dumps(result, allow_nan=False, ensure_ascii=False).encode())
            except (ConnectionError, BrokenPipeError):
                pass
            except Exception as exc:
                self.send(json.dumps(dict(error=str(exc))).encode(), status=400)

        def do_GET(self):
            if not self.headers_ok():
                return self.send_error(403)
            if self.path in ("/", "/index.html", "/desk.css", "/desk.js"):
                f = UI / ("index.html" if self.path == "/" else self.path[1:])
                data = f.read_bytes().replace(b"__LOCAL_TOKEN__", token.encode())
                return self.send(data, mimetypes.guess_type(f.name)[0] + "; charset=utf-8")
            with mutex:
                name = registry.get(self.path.removeprefix("/media/"))
            if not name or not self.path.startswith("/media/"):
                return self.send_error(404)
            try:
                f = pr.safe(root, name)
                n = f.stat().st_size
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
                start, stop = 0, n
                if match:
                    a, b = match.groups()
                    start = int(a) if a else max(0, n - int(b or "0"))
                    stop = min(n, int(b) + 1) if a and b else n
                    if not 0 <= start < stop:
                        return self.send_error(416)
                with f.open("rb") as stream:
                    self.begin(
                        mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                        stop - start,
                        206 if match else 200,
                    )
                    self.send_header("Accept-Ranges", "bytes")
                    if match:
                        self.send_header("Content-Range", f"bytes {start}-{stop-1}/{n}")
                    self.end_headers()
                    if self.command == "HEAD":
                        return
                    stream.seek(start)
                    while start < stop:
                        chunk = stream.read(min(stop - start, 256 * 1024))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        start += len(chunk)
            except ConnectionError:
                return
            except (OSError, ValueError):
                return self.send_error(404)

        do_HEAD = do_GET

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(root, port, *, open_browser=False):
    with server(root, port) as http:
        print(f"VAgent Studio  http://127.0.0.1:{http.server_port}/", flush=True)
        if open_browser:
            import webbrowser

            threading.Thread(
                target=webbrowser.open, args=(f"http://127.0.0.1:{http.server_port}/",), daemon=True
            ).start()
        http.serve_forever()
