"""Animation Studio cast and stage for the bedroom shadow experiment."""
from typing import Literal, get_args
import json

from pydantic import Field, model_validator
from .board import Spec, Voice, Board, Mood

Speaker = Literal["narrator", "mom", "ming"]
Actor = Literal["mom", "ming"]
Action = Literal["play", "discover", "point", "talk", "listen", "search", "think", "explain",
                 "lift", "grow", "shrink", "nod", "idea", "reflect", "compare", "recall", "test"]
Lens = Literal["two", "wide", "mom", "ming", "shadow", "toy", "side", "experiment", "over", "pair"]
Concept = Literal["", "Attention", "Perception", "Memory", "Thinking & reasoning",
                  "Problem-solving & learning", "Updating a belief", "Cognition", "Cognitive psychology",
                  "Metacognition"]
CHOICES = {key: list(get_args(kind)) for key, kind in {
    "speaker": Speaker, "performer": Actor, "action": Action, "camera": Lens, "mood": Mood,
    "concept": Concept,
}.items()}


class FamilyShot(Spec):
    text: str = Field(min_length=1, max_length=500)
    speaker: Speaker
    performer: Actor
    action: Action
    camera: Lens
    mood: Mood
    world: Literal["bedroom"] = "bedroom"
    subject: Literal["both"] = "both"
    pause: float = Field(default=.4, ge=0, le=8)
    concept: Concept = ""
    phrases: list[str] = Field(default_factory=list)
    phrase_cues: list[float] = Field(default_factory=list)

    @property
    def spoken_text(self):
        # Give both parts of the term their own stress in the US English voice.
        import re
        return re.sub(r"\bmetacognition\b", "meta-cognition", self.text, flags=re.I)


class FamilyBoard(Spec):
    format: Literal["vagent.family/1"] = "vagent.family/1"
    title: str = Field(min_length=1, max_length=120)
    lang: Literal["en"] = "en"
    voices: dict[Speaker, Voice]
    shots: list[FamilyShot] = Field(min_length=1)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def verify_cast(self):
        if set(self.voices) != set(get_args(Speaker)):
            raise ValueError("A family episode needs voices for Mom, Ming and Narrator")
        return self


def read_board(data):
    doc = json.loads(data)
    if isinstance(doc, dict) and doc.get("format") == "vagent.wild/1":
        from .wild import WildBoard
        return WildBoard.model_validate(doc)
    cls = FamilyBoard if isinstance(doc, dict) and doc.get("format") == "vagent.family/1" else Board
    return cls.model_validate(doc)
