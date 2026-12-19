"""Independent, read-only Studio roles over local Ollama or a trusted CLI.

A CLI must be explicitly configured by absolute path in VAGENT_CREW_ADAPTER.
It reads one JSON document on stdin and writes one JSON reply on stdout.
No application-provided executable, tool call, project path or model name is run.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import http.client
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

_MODEL = "qwen3-vl:2b-instruct"
_PORT = 11434
_TIMEOUT = 120
_DEADLINE = ContextVar("review_deadline", default=None)
_LIMIT = 64 * 1024


def _object(**properties):
    return dict(
        type="object", properties=properties, required=list(properties), additionalProperties=False
    )


def _load(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("AI 回复包含重复字段")
        return result

    if len(raw) > _LIMIT:
        raise ValueError("AI 回复超过大小限制")
    try:
        result = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise ValueError("AI 回复必须为有效 JSON") from None
    if not isinstance(result, dict):
        raise ValueError("AI 回复必须为 JSON 对象")
    return result


@contextmanager
def until(deadline):
    """Share the remaining production budget only with calls in this context."""
    previous = _DEADLINE.get()
    token = _DEADLINE.set(min(previous, deadline) if previous is not None else deadline)
    try:
        yield
    finally:
        _DEADLINE.reset(token)


def _timeout(maximum):
    deadline = _DEADLINE.get()
    if deadline is None:
        return maximum
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("审片时间预算已用完")
    return min(maximum, left)


def _request(route, body=None):
    # HTTPConnection uses a fixed numeric loopback host, no proxy discovery or redirects.
    conn = http.client.HTTPConnection("127.0.0.1", _PORT, timeout=_timeout(1.5 if body is None else _TIMEOUT))
    try:
        payload = (
            json.dumps(body, ensure_ascii=False, allow_nan=False).encode() if body is not None else None
        )
        conn.request("POST" if payload else "GET", route, payload, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"本地 Ollama 返回 HTTP {response.status}")
        return _load(response.read(_LIMIT + 1))
    except (OSError, http.client.HTTPException):
        raise ValueError("本地 Ollama 未就绪或请求超时") from None
    finally:
        conn.close()


def _backend():
    configured = os.environ.get("VAGENT_CREW_ADAPTER")
    if configured is not None:
        path = Path(configured)
        if not (path.is_absolute() and path.is_file() and os.access(path, os.X_OK)):
            raise ValueError("VAGENT_CREW_ADAPTER 必须是可信的绝对可执行文件路径")
        return path
    models = _request("/api/tags").get("models")
    if isinstance(models, list):
        for model in models:
            if (
                isinstance(model, dict)
                and model.get("name") == _MODEL
                and not model.get("remote_host")
                and not model.get("remote_model")
                and isinstance(model.get("details"), dict)
                and model["details"].get("format") == "gguf"
            ):
                return None
    raise ValueError("本地 Ollama 缺少 " + _MODEL)


def available() -> bool:
    """Probe only the configured local runtime. Never start it or fetch weights."""
    try:
        _backend()
        return True
    except (OSError, ValueError):
        return False


def _cli(path, request):
    # Isolate working files and environment. A local operator must trust the binary.
    with tempfile.TemporaryDirectory(prefix="vagent-crew-") as work, tempfile.TemporaryFile() as reply:
        env = {
            "HOME": work,
            "TMPDIR": work,
            "PATH": "/usr/bin:/bin:/opt/homebrew/bin",
            "LANG": "en_US.UTF-8",
        }
        try:
            timeout = _timeout(_TIMEOUT)
            with subprocess.Popen(
                [str(path)],
                cwd=work,
                env=env,
                stdin=subprocess.PIPE,
                stdout=reply,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            ) as proc:
                try:
                    proc.communicate(
                        json.dumps(request, ensure_ascii=False, allow_nan=False).encode(),
                        timeout=timeout,
                    )
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    raise ValueError("AI 角色适配器超时") from None
                if proc.returncode:
                    raise ValueError("AI 角色适配器执行失败")
        except OSError:
            raise ValueError("无法启动 AI 角色适配器") from None
        reply.seek(0)
        return _load(reply.read(_LIMIT + 1))


def _ollama(request, *, visual_proof=False):
    context = request["context"].copy()
    images = context.pop("images", [])
    user = {"role": "user", "content": json.dumps(context, ensure_ascii=False, allow_nan=False)}
    if images:
        user["images"] = images
    answer = _request(
        "/api/chat",
        dict(
            model=_MODEL,
            stream=False,
            format=request["schema"],
            # A proof is followed by another Blender process. Avoid retaining
            # model weights alongside it, including on an existing Ollama server.
            keep_alive=0 if visual_proof else "2m",
            options=dict(temperature=0, num_ctx=4096 if visual_proof else 8192,
                         num_predict=384 if visual_proof else 1200),
            messages=[{"role": "system", "content": request["instructions"]}, user],
        ),
    )
    message = answer.get("message")
    if (
        answer.get("done") is not True
        or answer.get("done_reason") == "length"
        or not isinstance(message, dict)
        or message.get("tool_calls")
        or not isinstance(message.get("content"), str)
    ):
        raise ValueError("本地模型回复不完整")
    return _load(message["content"])
