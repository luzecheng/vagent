"""Local applicability planning for the HAVE taxonomy in docs/critic-v2/have.md.

The caller supplies intent and independently observed tags for the same scope.
Planning neither invokes evaluators nor asserts that any requirement was met.
"""
from __future__ import annotations

from collections.abc import Iterable

_VIDEO = "video_quality"
_AUDIO = "audio_quality"
_AV = "audio_video_consistency"
_INPUT = "condition_consistency"

# Paper dimension IDs remain stable even if a new evaluator becomes available.
# Each trigger denotes a condition in the brief or evidence in the actual cut.
_DIMENSIONS = (
    (1, _VIDEO, "image_quality", None),
    (2, _VIDEO, "aesthetic_quality", None),
    (3, _VIDEO, "background_consistency", "background"),
    (4, _VIDEO, "human_identity", "human"),
    (5, _VIDEO, "human_clothes", "clothes"),
    (6, _AUDIO, "stability", "speech"),
    (7, _AUDIO, "purity", "speech"),
    (8, _AUDIO, "acoustic_fullness", "audio"),
    (9, _AUDIO, "naturalness", "speech"),
    (10, _AUDIO, "speech_clarity", "speech"),
    (11, _AV, "subject_consistency", "subject"),
    (12, _AV, "action_consistency", "action"),
    (13, _AV, "scene_consistency", "scene_audio"),
    (14, _AV, "causality_consistency", "causality"),
    (15, _AV, "scale_consistency", "scale"),
    (16, _AV, "spatial_consistency", "spatial"),
    (17, _AV, "atmosphere_consistency", "atmosphere"),
    (18, _AV, "lip_synchronization", "visible_speaker"),
    (19, _AV, "time_synchronization", "timed_event"),
    (20, _AV, "multi_shot_consistency", "multi_shot"),
    (21, _AV, "audio_video_plausibility", "sfx"),
    (22, _INPUT, "text_video_consistency", "text"),
    (23, _INPUT, "text_audio_consistency", "text"),
    (24, _INPUT, "text_av_consistency", "text"),
    (25, _INPUT, "text_video_style_consistency", "style"),
)

_INTENT_ONLY = {"style", "text", "forbid_speech"}
_TAGS = {trigger for _, _, _, trigger in _DIMENSIONS if trigger} | _INTENT_ONLY
_AUDIO_EVENTS = ("speech", "scene_audio", "sfx", "subject", "visible_speaker")


def _validate(source: str, tags: dict) -> None:
    if not isinstance(tags, dict):
        raise ValueError(f"{source} must be a dictionary")
    allowed = _TAGS if source == "intent" else _TAGS - _INTENT_ONLY
    for key, value in tags.items():
        if key not in allowed or (value is not None and type(value) is not bool):
            raise ValueError(f"{source}.{key}: expected a known boolean or null tag")
    if tags.get("audio") is False and any(tags.get(k) for k in _AUDIO_EVENTS):
        raise ValueError(f"{source}.audio=false conflicts with an audio event")
    if tags.get("human") is False and tags.get("clothes"):
        raise ValueError(f"{source}.human=false conflicts with human clothing")
    if tags.get("speech") is False and tags.get("visible_speaker"):
        raise ValueError(f"{source}.speech=false conflicts with visible speaker")
    if tags.get("forbid_speech") and (tags.get("speech") or tags.get("visible_speaker")):
        raise ValueError("intent cannot both require and forbid speech")


def select_checks(intent: dict, signals: dict, *, required: Iterable[int] = ()) -> list[dict]:
    """Return one row per dimension, in order, for a film, shot or event.

    Flags are boolean or None (unknown). Use intent.text=False for a reference
    with no instructions, intent.audio=False for deliberate silence, and
    intent.speech=False for a wordless film. A visible_speaker is an assigned
    speaking mouth, not a bystander or off-screen narrator. A timed_event can
    be a single shutter click. Explicit required IDs preserve prior obligations
    during a repair, even when their original triggers disappear.

    An unresolved row is distinct from a confirmed exclusion. Neither is a pass.
    """
    _validate("intent", intent)
    _validate("signals", signals)
    if not isinstance(required, Iterable) or isinstance(required, (str, bytes, dict)):
        raise ValueError("required must be an iterable of dimension IDs")
    frozen = set()
    for number in required:
        if type(number) is not int or not 1 <= number <= len(_DIMENSIONS):
            raise ValueError("required dimension must be an integer from 1 to 25")
        frozen.add(number)

    rows = []
    for number, domain, name, trigger in _DIMENSIONS:
        sources = ["required"] if number in frozen else []
        if trigger is None:
            sources.append("baseline")
        if number == 23 and intent.get("forbid_speech"):
            sources.append("intent.forbid_speech")
        excluded = []
        for source, tags in (("intent", intent), ("signals", signals)):
            if trigger and tags.get(trigger) is True:
                sources.append(f"{source}.{trigger}")
            if trigger and tags.get(trigger) is False:
                excluded.append(f"{source}.{trigger}")
            if trigger == "speech" and tags.get("visible_speaker"):
                sources.append(f"{source}.visible_speaker")
            if trigger == "audio" and not tags.get("audio"):
                sources.extend(f"{source}.{k}" for k in _AUDIO_EVENTS if tags.get(k))
            if trigger in _AUDIO_EVENTS and tags.get("audio") is False:
                excluded.append(f"{source}.audio")
            if trigger in ("speech", "visible_speaker") and tags.get("forbid_speech"):
                excluded.append("intent.forbid_speech")
            if trigger == "visible_speaker" and tags.get("speech") is False:
                excluded.append(f"{source}.speech")
            if trigger == "clothes" and tags.get("human") is False:
                excluded.append(f"{source}.human")

        # Keep the text-conditioned AV baseline unless the brief opts out.
        # An observed missing track alone must never remove the audio check.
        if trigger in ("audio", "text") and intent.get(trigger) is None and not sources:
            sources.append("baseline")
        if sources:
            applicability = "applicable"
            reason = "检查依据为 " + ", ".join(sources)
        elif excluded:
            applicability = "not_applicable"
            reason = "排除依据为 " + ", ".join(excluded)
        else:
            applicability = "unknown"
            reason = f"缺少 {trigger} 的适用性证据"
        rows.append(dict(
            dimension_id=number, domain=domain, name=name, selected=bool(sources),
            applicability=applicability, reason=reason, required_by=sources,
        ))
    return rows
