"""TTS provider registry. Add a provider by implementing tts.base.Provider and registering it here."""
from __future__ import annotations

from .base import Provider, Speech, Unit  # noqa: F401


def get_provider(spec: dict, models_dir: str) -> Provider:
    name = spec["provider"]
    if name == "personal_clone":
        from story.personal_voice import PersonalCloneProvider

        return PersonalCloneProvider(seed=spec.get("seed", 42))
    if name == "doubao":
        from .doubao import DoubaoProvider

        return DoubaoProvider()
    if name == "kokoro":
        from .kokoro import KokoroProvider

        from ..config import PROJECT

        return KokoroProvider(models_dir, spec.get("model", "v1.0"), PROJECT / "config/zh_pronunciation.yaml")
    if name == "cosyvoice":
        from .cosyvoice import CosyVoiceProvider

        reference_voice = spec.get("reference_voice")
        return CosyVoiceProvider(spec.get("model", "cosyvoice2"), timeout_s=spec.get("timeout_s"),
                                 log_path=spec.get("log_path"), seed=spec.get("seed"),
                                 keepalive_s=spec.get("keepalive_s"),
                                 reference_voice=reference_voice if reference_voice == spec.get("voice") else None)
    raise ValueError(f"unknown TTS provider: {name}")
