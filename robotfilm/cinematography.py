"""Deterministic camera and performance choices in episode time, before WebGL sampling."""
import re

MOVES = {"push", "pull", "pan", "truck", "follow", "hold"}


def direct_shots(shots, raw_shots, beats, walks, cues, peaks, *, locked=False):
    for i, (shot, raw, beat) in enumerate(zip(shots, raw_shots, beats)):
        a, b = shot["start"], shot["end"]
        text = " ".join(str(raw.get(k) or "") for k in ("narration", "line", "text", "quote"))
        gestures = [c for c in cues if a <= c["t_start"] < b]
        kinds = {c["kind"] for c in gestures}
        walking = any(w["t0"] < b and w["t1"] > a for w in walks)
        # Favor question and contrast over generic emotional keywords.
        if "？" in text or "?" in text or "think_temple" in kinds:
            feeling, move = "curious", "push"
        elif "compare_ab" in kinds or re.search(r"相比|比较|相反|而是|对比|\b(versus|whereas|compared|instead)\b", text, re.I):
            feeling, move = "contrast", "pan"
        elif re.search(r"风险|失去|焦虑|危险|恐惧|\b(risk|fear|danger|loss)\b", text, re.I) or beat.get("mood") == "tension":
            feeling, move = "tense", "push"
        elif i == len(shots)-1 or "heart_sincere" in kinds or shot["mood"] == "happy":
            feeling, move = "warm", "pull"
        elif shot["archetype"] == "present_sky" or "sky_guide" in kinds:
            feeling, move = "discover", "truck"
        else:
            feeling, move = "explain", "truck" if i % 2 else "pull"
        # A walking entrance may end before the line: hand back to the line's move at rest.
        manual = beat.get("camera_move")
        override = beat.get("world_state")
        custom_rig = beat.get("camera_rig") or (isinstance(override, dict) and override.get("camera_rig"))
        if manual in MOVES:
            move = manual
        elif custom_rig or b-a < 1.2:
            move = "hold"
        freeze = locked or shot.get("layout_mode") == "editorial"
        if freeze:
            move = "hold"
        focus = "eyes"
        if move != "hold" and shot["framing"] != "closeup":
            if "sky_guide" in kinds or feeling == "discover":
                focus = "reveal"
            elif i == 0 and b-a > 2.6:
                focus = "establish"
        if shot.get("layout_mode") == "holo_split" and not freeze:
            focus = "panel"
        accents = [p for p in peaks if a+.25 < p["t"] < b-.25]
        hit = max(accents, key=lambda p:p["strength"])["t"] if accents else a+(b-a)*.48
        glance = next((g["t_start"] for g in gestures if g["kind"] == "sky_guide"), hit)
        shot["performance"] = {
            "emotion": feeling, "move": move, "focus": focus,
            "track_walk": walking and not freeze and manual is None and not custom_rig,
            "accent": round(hit, 4), "glance": round(glance, 4),
        }
