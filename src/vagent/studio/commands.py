"""Local Studio transports. Remote work is opt-in only on the CLI."""

import contextlib
import json
import sys
from pathlib import Path

from .service import TOOLS, call

COMMANDS = ("desk", "call", "mcp")


def register(sub):
    for command, help_text in [
        ("desk", "本地导演工作台"),
        ("call", "执行工作台操作，输出 JSON"),
        ("mcp", "MCP stdio 本地服务"),
    ]:
        parser = sub.add_parser(command, help=help_text)
        parser.add_argument("root", type=Path, help="作品库或单个项目目录")
        if command == "desk":
            parser.add_argument("--port", type=int, default=4190)
            parser.add_argument("--open", action="store_true", help="在默认浏览器打开")
        if command == "call":
            parser.add_argument("operation", choices=[*TOOLS, "tools"])
            parser.add_argument(
                "params", nargs="?", default="{}", help="JSON 操作参数或 - 从标准输入读取"
            )
            parser.add_argument("--allow-remote", action="store_true", help="只用于显式提交远端模型任务")
            parser.add_argument("--budget", type=int, default=0, help="项目累计估算点数上限")


def _json(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"))


def _mcp_request(root, req, session):
    def error(code, msg):
        return {"error": {"code": code, "message": msg}}

    method = req.get("method")
    if req.get("jsonrpc") != "2.0" or not isinstance(method, str):
        return error(-32600, "Invalid Request")
    params = req.get("params", {})
    if not isinstance(params, dict):
        return error(-32602, "Invalid params")
    if method == "notifications/initialized" and session["phase"] == "initializing":
        session["phase"] = "ready"
    if "id" not in req:
        return
    if type(req["id"]) not in (str, int):
        return error(-32600, "Invalid request ID")
    if method == "initialize":
        if session["phase"] != "new" or not isinstance(params.get("protocolVersion"), str):
            return error(-32602, "Expected a new session and protocolVersion")
        session["phase"] = "initializing"
        result = dict(
            protocolVersion="2025-06-18",
            capabilities={"tools": {"listChanged": False}},
            serverInfo=dict(name="vagent-studio", version="1.0.0"),
            instructions="Call library then open. Pass the current version as parent and copy source for edits. Outputs are local candidates. No remote jobs.",
        )
    elif method == "ping":
        result = {}
    elif session["phase"] != "ready":
        return error(-32002, "Initialize first")
    elif method == "tools/list":
        result = dict(tools=list(TOOLS.values()))
    elif method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or name not in TOOLS:
            return error(-32602, "Unknown tool")
        try:
            with contextlib.redirect_stdout(sys.stderr):
                data = call(root, name, params.get("arguments", {}))
            result = dict(
                content=[dict(type="text", text=_json(data))], structuredContent=data, isError=False
            )
        except Exception as exc:
            result = dict(content=[dict(type="text", text=str(exc))], isError=True)
    else:
        return error(-32601, "Method not found")
    return dict(result=result)


def serve_mcp(root, lines, out):
    session = {"phase": "new"}
    for line in lines:
        try:
            req = json.loads(line)
        except ValueError:
            req = None
            response = dict(error=dict(code=-32700, message="Parse error"))
        else:
            response = (
                _mcp_request(root, req, session)
                if isinstance(req, dict)
                else dict(error=dict(code=-32600, message="Invalid Request"))
            )
        if response is not None:
            ident = req.get("id") if isinstance(req, dict) else None
            print(
                _json(dict(jsonrpc="2.0", id=ident if type(ident) in (int, str) else None, **response)),
                file=out,
                flush=True,
            )


def run(args):
    try:
        root = args.root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("需要目录")
        if args.studio_command == "desk":
            from .web import serve

            serve(root, args.port, open_browser=args.open)
        elif args.studio_command == "mcp":
            serve_mcp(root, sys.stdin, sys.stdout)
        else:
            if args.operation == "tools":
                data = list(TOOLS.values())
            else:
                params = json.loads(sys.stdin.read() if args.params == "-" else args.params)
                with contextlib.redirect_stdout(sys.stderr):
                    data = call(
                        root, args.operation, params, allow_remote=args.allow_remote, budget=args.budget
                    )
            print(_json(data))
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"Studio · {exc}", file=sys.stderr)
        return 1
