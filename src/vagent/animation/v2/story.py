"""Explainable, local script annotations; explicit direction overrides lexical hints."""

from __future__ import annotations


def analyze(text, rules):
    low = text.casefold()
    roles = [role for role, names in rules["aliases"].items() if any(s.casefold() in low for s in names)]
    evidence = {name: [k for k in words if k.casefold() in low] for name, words in rules["emotions"].items()}
    hits = {name: matches for name, matches in evidence.items() if matches}
    mood = next(iter(hits), "neutral")
    lens = next(
        (style for style in ("insert", "reaction") if any(k.casefold() in low for k in rules[style])), "two"
    )
    return dict(text=text, roles=roles, emotion=mood, evidence=hits, camera=lens, ambiguous=len(hits) != 1)


def direct(script, shots, rules, library):
    """Associate ordered visual beats with script evidence and explicit overrides."""
    paragraphs = [
        analyze(line.strip(), rules)
        for line in script.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    rows = []
    for shot in shots:
        match = analyze(shot["visual"], rules)
        chosen = shot.get("emotion") or match["emotion"]
        if chosen not in library["presets"]:
            raise ValueError(f"Unknown direction {chosen}")
        indices = shot.get("paragraphs", [])
        if any(type(i) != int or not 0 <= i < len(paragraphs) for i in indices):
            raise ValueError("Invalid script reference")
        actors = dict(shot.get("other", {}))
        if "lead" in shot:
            actors[shot["lead"]] = chosen
        for role, mood in actors.items():
            if role not in rules["aliases"] or mood not in library["presets"]:
                raise ValueError(f"Unknown role or intent {role}/{mood}")
        rows.append(
            dict(
                match,
                actors=actors,
                shot=shot["id"],
                start=shot["start"],
                end=shot["end"],
                directed_emotion=chosen,
                source_paragraphs=indices,
                override=bool(shot.get("emotion")),
            )
        )
    return dict(script=paragraphs, shots=rows)
