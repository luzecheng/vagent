"""CosyVoice provider: talks to engines/cosyvoice_worker.py running in its own environment.

CosyVoice exposes no durations, so this provider returns proportional timings
inside the audible span (exact=False); subtitles.align refines them with
Whisper word timestamps when faster-whisper is installed.
"""
from __future__ import annotations

import atexit
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import tempfile
import time
from datetime import datetime

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from ..config import PROJECT
from .base import DOTTED_INITIALISM, SR, Speech, proportional_timings, speech_bounds

WORKER = PROJECT / "engines/cosyvoice_worker.py"
PYTHON = PROJECT / "engines/cosyvoice/.venv/bin/python"


class CosyVoiceProvider:
    name = "cosyvoice"

    def __init__(self, model: str = "cosyvoice2", timeout_s: float | None = None,
                 log_path: str | Path | None = None, seed: int | None = None,
                 keepalive_s: float | None = None, reference_voice: str | None = None):
        self.model = model
        self.reference_voice = reference_voice
        self.reference_profile = None
        if reference_voice:
            kind, _, name = reference_voice.partition(":")
            if kind != "cv2" or not name or Path(name).name != name:
                raise ValueError("reference_voice requires a cv2: speaker with a WAV and transcript")
            prompt = PROJECT / "engines/prompts"
            digests = [hashlib.sha256((prompt / f"{name}.{ext}").read_bytes()).hexdigest()
                       for ext in ("wav", "txt")]
            self.reference_profile = f"zero_shot:{reference_voice}:{':'.join(digests)}"
        self._proc: subprocess.Popen | None = None
        self.timeout_s = float(timeout_s if timeout_s is not None else os.environ.get("VAGENT_COSYVOICE_TIMEOUT_S", "120"))
        configured_log = log_path or os.environ.get("VAGENT_COSYVOICE_LOG")
        self.log_path = Path(configured_log) if configured_log else PROJECT / "output/cosyvoice_worker.stderr.log"
        self._stderr_handle = None
        raw_seed = seed if seed is not None else os.environ.get("VAGENT_COSYVOICE_SEED", "42")
        self.seed = int(raw_seed) if str(raw_seed).strip() else 42
        self.keepalive_s = (
            float(keepalive_s)
            if keepalive_s is not None
            else float(os.environ.get("VAGENT_COSYVOICE_KEEPALIVE_S", "3600"))
        )

    def cache_identity(self) -> dict:
        identity = {"provider": self.name, "model": self.model, "seed": self.seed, "rev": 2}
        if self.reference_profile:
            identity["reference_profile"] = self.reference_profile
        return identity

    def prepare_text(self, text: str, lang: str) -> str:
        """Keep letters together through CosyVoice's Chinese punctuation conversion."""
        if lang != "zh":
            return text
        return DOTTED_INITIALISM.sub(lambda match: match[0].replace(".", ""), text)

    def available(self) -> bool:
        return PYTHON.exists() and WORKER.exists()

    def _worker(self) -> subprocess.Popen:
        if self._proc is None or self._proc.poll() is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self._stderr_handle = self.log_path.open("a", encoding="utf-8", buffering=1)
            self._stderr_handle.write(f"\n[{datetime.now().isoformat(timespec='seconds')}] start model={self.model}\n")
            self._proc = subprocess.Popen([str(PYTHON), str(WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=self._stderr_handle, text=True, bufsize=1)
            atexit.register(self.close)
        return self._proc

    def close(self) -> None:
        if self._proc and self._proc.poll() is None:
            if self._proc.stdin and not self._proc.stdin.closed:
                self._proc.stdin.close()
            try:
                # A failed model import must not turn a bounded synthesis into another
                # unbounded wait while the worker drains its own startup path.
                self._proc.wait(timeout=min(2.0, max(0.1, self.timeout_s)))
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait(timeout=2)
        if self._stderr_handle:
            self._stderr_handle.close()
            self._stderr_handle = None

    def _log_tail(self, lines: int = 20) -> str:
        try:
            return "\n".join(self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
        except OSError:
            return "(worker stderr log unavailable)"

    def _phase_from_log(self) -> str:
        text = self._log_tail(80)
        phases = [line.split("phase=", 1)[1].split()[0]
                  for line in text.splitlines() if "phase=" in line and "start" in line]
        return phases[-1] if phases else "unknown"

    def _direct_reply(self, payload):
        proc = self._worker()
        proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        proc.stdin.flush()
        started = time.monotonic()
        selector = selectors.DefaultSelector()
        try:
            selector.register(proc.stdout, selectors.EVENT_READ)
            ready = selector.select(timeout=self.timeout_s)
        finally:
            selector.close()
        if not ready:
            self.close()
            phase = self._phase_from_log()
            raise TimeoutError(
                f"CosyVoice timed out during {phase} after {self.timeout_s:.1f}s "
                f"model={self.model!r}, voice={payload.get('voice')!r}; worker output was silent; "
                f"stderr_log={self.log_path}\n{self._log_tail()}"
            )
        raw = proc.stdout.readline()
        try:
            reply = json.loads(raw or '{"ok": false, "error": "worker exited"}')
        except json.JSONDecodeError as exc:
            self.close()
            raise RuntimeError(
                f"CosyVoice returned invalid worker JSON after {time.monotonic() - started:.1f}s; "
                f"stderr_log={self.log_path}\n{self._log_tail()}"
            ) from exc
        return reply

    def _dispatch(self, payload: dict) -> dict:
        idle = float(os.environ.get("VAGENT_COSYVOICE_KEEPALIVE_S", str(self.keepalive_s)))
        if idle > 0 and os.name == "posix":
            from .warm_worker import exchange
            return exchange(PYTHON, WORKER, self.log_path, self.model, payload, self.timeout_s, idle)
        return self._direct_reply(payload)

    def worker_status(self) -> dict:
        from .warm_worker import status
        return status(PYTHON, WORKER, self.model)

    def warmup(self, voice: str = "cv2:me") -> dict:
        """Start/reuse the resident warm worker and pre-load model + prompt acoustic features."""
        reply = self._dispatch({"action": "warmup", "voice": voice})
        if not reply.get("ok"):
            raise RuntimeError(f"CosyVoice warmup failed: {reply.get('error')}; stderr_log={self.log_path}")
        return reply

    def stop_worker(self) -> bool:
        from .warm_worker import stop
        return stop(PYTHON, WORKER, self.model)

    def synth(self, text: str, lang: str, voice: str, speed: float,
              instruct: str | None = None, seed: int | None = None) -> Speech:
        effective_seed = self.seed if seed is None else int(seed)
        with tempfile.TemporaryDirectory(prefix="vagent-cv-") as tmp:
            out = Path(tmp) / "clip.wav"
            payload = {"text": self.prepare_text(text, lang), "voice": voice, "speed": speed,
                       "seed": effective_seed, "out": str(out)}
            if voice == self.reference_voice:
                # The worker also accepts inline style tags. Strip those on direct provider calls.
                payload["text"] = re.sub(r"^(?:\s*\[(?:instruct|emotion):[^\]]*\]\s*)+", "", payload["text"])
            elif instruct:
                payload["instruct"] = instruct
            reply = self._dispatch(payload)
            if not reply.get("ok"):
                phase = reply.get("phase", "unknown")
                raise RuntimeError(
                    f"CosyVoice {phase} failed: {reply.get('error')}; stderr_log={self.log_path}\n{self._log_tail()}"
                )
            audio, rate = sf.read(out, dtype="float32")
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        if rate != SR:
            audio = resample_poly(audio, SR, rate).astype(np.float32)
        start, end = speech_bounds(audio)
        notes = ["timing from audible span; refine with Whisper alignment"]
        if voice == self.reference_voice:
            notes.append(self.reference_profile)
        return Speech(audio, proportional_timings(text, lang, start, end), False, engine=f"cosyvoice:{voice}",
                      notes=notes)
