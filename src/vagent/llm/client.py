"""Provider-neutral structured LLM calls.

Every call has a pydantic model: the JSON schema is sent to the CLI for
structured output, the reply is validated locally, and on failure the
rejected answer and the reasons are fed back for a corrected attempt (config.llm.retries).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import TypeVar

from pydantic import BaseModel, ValidationError

M = TypeVar("M", bound=BaseModel)


class LLMError(RuntimeError):
    pass


def _codex_schema(schema: dict) -> dict:
    """Make Pydantic's JSON Schema acceptable to Codex response_format."""
    def walk(value):
        if isinstance(value, dict):
            if value.get("type") == "object":
                value["additionalProperties"] = False
            if value.get("type") == "object" and isinstance(value.get("properties"), dict):
                # Codex response_format requires every declared property to
                # be listed as required, including Pydantic fields with
                # defaults. Their nullable/default semantics remain in the
                # property schema itself.
                value["required"] = list(value["properties"])
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    result = json.loads(json.dumps(schema))
    walk(result)
    return result


def _has_free_form_object(value) -> bool:
    """Codex response schemas cannot express Pydantic ``dict`` fields."""
    if isinstance(value, dict):
        if value.get("type") == "object" and "properties" not in value and value.get("additionalProperties") is True:
            return True
        return any(_has_free_form_object(child) for child in value.values())
    if isinstance(value, list):
        return any(_has_free_form_object(child) for child in value)
    return False


def claude_binary() -> str:
    configured = os.environ.get("VAGENT_CLAUDE_BIN", "").strip()
    return configured or str(Path.home() / ".local/bin/claude")


def codex_binary() -> str:
    configured = os.environ.get("VAGENT_CODEX_BIN", "").strip()
    return configured or "codex"


def _environment() -> dict:
    env = dict(os.environ)
    proxy = env.get("VAGENT_CLAUDE_PROXY", "").strip()
    if proxy:
        for name in ("ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy"):
            env.pop(name, None)
        env["HTTP_PROXY"] = env["HTTPS_PROXY"] = proxy
    return env


def _call_cli(system: str, user: str, schema: dict, model: str, timeout: int) -> dict:
    command = [claude_binary(), "-p", "--model", model, "--tools", "", "--no-session-persistence",
               "--setting-sources", "", "--strict-mcp-config", "--system-prompt", system,
               "--output-format", "json", "--json-schema", json.dumps(schema)]
    with tempfile.TemporaryDirectory(prefix="vagent-llm-") as workdir:
        try:
            done = subprocess.run(command, input=user, capture_output=True, text=True, timeout=timeout,
                                  cwd=workdir, env=_environment())
        except subprocess.TimeoutExpired as exc:
            raise LLMError(f"Claude CLI gave no answer within {timeout}s") from exc
        except OSError as exc:
            raise LLMError(f"cannot start Claude CLI ({claude_binary()}): {exc}") from exc
    try:
        payload = json.loads(done.stdout)
    except json.JSONDecodeError as exc:
        raise LLMError(f"Claude CLI exit {done.returncode}: {(done.stderr or done.stdout).strip()[-300:]}") from exc
    if payload.get("is_error"):
        raise LLMError(f"Claude CLI error: {str(payload.get('result'))[:300]}")
    result = payload.get("structured_output")
    if not isinstance(result, dict):
        raise LLMError("Claude CLI returned no structured output")
    return result


def _call_codex(system: str, user: str, schema: dict, model: str, timeout: int,
                ignore_user_config: bool = False) -> dict:
    """Run Codex as a bounded, read-only text inference subprocess.

    The temporary cwd, explicit no-session mode and read-only sandbox ensure
    this provider cannot write the repository.  We retain the user's Codex
    config because it carries the currently authenticated provider/model; the
    prompt forbids tool use and the subprocess has no write permission.
    """
    prompt = system + "\n\nUser task:\n" + user
    schema_for_cli = None if _has_free_form_object(schema) else _codex_schema(schema)
    if schema_for_cli is None:
        prompt += "\n\nReturn only valid JSON. The application will validate it against its local schema."
    with tempfile.TemporaryDirectory(prefix="vagent-codex-llm-") as workdir:
        schema_path = Path(workdir) / "schema.json"
        # Keep the CLI's final-message file outside the read-only inference
        # cwd; some Codex builds treat output files inside that cwd as a model
        # write and leave them empty under --sandbox read-only.
        output_handle, output_name = tempfile.mkstemp(prefix="vagent-codex-output-", suffix=".json")
        os.close(output_handle)
        output_path = Path(output_name)
        if schema_for_cli is not None:
            schema_path.write_text(json.dumps(schema_for_cli, ensure_ascii=False), encoding="utf-8")
        command = [codex_binary(), "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral"]
        if ignore_user_config:
            command.append("--ignore-user-config")
        command += ["--output-last-message", str(output_path), "--color", "never"]
        if schema_for_cli is not None:
            command += ["--output-schema", str(schema_path)]
        if model and model not in {"sonnet", "claude", "default"}:
            command += ["--model", model]
        command += ["-"]
        try:
            done = subprocess.run(command, input=prompt, capture_output=True, text=True,
                                  timeout=timeout, cwd=workdir, env=dict(os.environ))
        except subprocess.TimeoutExpired as exc:
            raise LLMError(f"Codex CLI gave no answer within {timeout}s") from exc
        except OSError as exc:
            raise LLMError(f"cannot start Codex CLI ({codex_binary()}): {exc}") from exc
        try:
            if not output_path.is_file():
                detail = (done.stderr or done.stdout).strip()[-500:]
                raise LLMError(f"Codex CLI exit {done.returncode}: {detail}")
            raw_output = output_path.read_text(encoding="utf-8")
            try:
                try:
                    result = json.loads(raw_output)
                except json.JSONDecodeError:
                    cleaned = raw_output.strip().removeprefix("```json").removesuffix("```").strip()
                    result = json.loads(cleaned)
            except json.JSONDecodeError as exc:
                detail = raw_output[-300:] or (done.stderr or done.stdout).strip()[-500:]
                raise LLMError(f"Codex CLI returned invalid structured JSON: {detail}") from exc
        finally:
            output_path.unlink(missing_ok=True)
        if not isinstance(result, dict):
            raise LLMError("Codex CLI returned non-object structured output")
        return result


def _correction(rejected: dict, feedback: str) -> str:
    """Retry prompt tail. With the rejected answer shown, the model corrects it in place; asked to start over,
    it drafts a fresh answer that tends to bring new mistakes, so retries never converge."""
    return ("\n\nYour previous answer (below) was rejected for these reasons:\n" + feedback +
            "\n\nReturn that answer corrected: change only what these reasons require and keep everything "
            "else exactly as it was.\n\nPrevious answer:\n" + json.dumps(rejected, ensure_ascii=False))


def structured(model_cls: type[M], system: str, user: str, config: dict, log=None, validate=None,
               capture=None) -> M:
    """Ask for JSON matching model_cls; `validate(obj)` may return extra error strings (semantic checks)."""
    settings = config["llm"]
    schema = model_cls.model_json_schema()
    provider = settings.get("provider")
    if not provider:
        raise LLMError("LLM provider must be selected explicitly in config.llm.provider")
    if provider not in {"claude_cli", "codex_cli"}:
        raise LLMError(f"unsupported explicit LLM provider: {provider}")
    feedback = ""  # set only after an answer arrived and was rejected; `rejected` then holds that answer
    rejected: dict = {}
    last_error = ""
    for attempt in range(1, settings["retries"] + 1):
        prompt = user if not feedback else user + _correction(rejected, feedback)
        try:
            caller = _call_codex if provider == "codex_cli" else _call_cli
            if provider == "codex_cli":
                raw = caller(system, prompt, schema, settings.get("codex_model", settings.get("model", "")),
                             settings["timeout_s"], settings.get("codex_ignore_user_config", False))
            else:
                raw = caller(system, prompt, schema, settings.get("model", ""), settings["timeout_s"])
            rejected = raw
            if capture:
                capture(raw)
            obj = model_cls.model_validate(raw)
            problems = list(validate(obj)) if validate else []
            if not problems:
                if log:
                    log.event("llm", f"{provider}:{model_cls.__name__} ok (attempt {attempt})")
                return obj
            feedback = "\n".join(f"- {p}" for p in problems)
            last_error = feedback
        except ValidationError as exc:
            feedback = f"- schema validation failed: {exc.errors()[:5]}"
            last_error = feedback
        except LLMError as exc:
            last_error = str(exc)
            feedback = ""
        if log:
            log.event("llm", f"{provider}:{model_cls.__name__} attempt {attempt} rejected: {last_error[:200]}", autofix=True)
    raise LLMError(f"{model_cls.__name__}: no valid answer after {settings['retries']} attempts: {last_error}")
