"""Input contract for the After Rain rig. Values use metres, millimetres and seconds."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..v2.cache import digest, fingerprint

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
TEMPLATE = REPO / "examples/animation/cinema-v3/after-rain.json"
DEFAULT_LIBRARY = REPO / "output/Animation-Studio/Curly-V2/library"
FORMAT = "vagent.cinema/3"
PHASES = ("init", "bake", "preview", "render", "compose", "verify", "pack")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, validate_default=True)


class Coat(Settings):
    density: float = Field(ge=0, le=4)
    length: float = Field(gt=0, le=.02)
    lay: float = Field(ge=-1, le=1)


class Light(Settings):
    sun: float = Field(ge=0, le=100)
    sky: float = Field(ge=0, le=10)
    fill: float = Field(ge=0, le=1000)
    exposure: float = Field(ge=-5, le=5)


class Lens(Settings):
    lens_mm: float = Field(ge=15, le=135)
    aperture: float = Field(ge=.4, le=32)
    shutter: float = Field(ge=0, le=1)


class Weather(Settings):
    rain: int = Field(ge=0, le=600)
    snow: int = Field(ge=0, le=600)
    smoke: int = Field(ge=0, le=20)
    ripples: float = Field(ge=0, le=3)
    spray: int = Field(ge=0, le=300)


class Gait(Settings):
    steps: int = Field(ge=4, le=22)
    stride: float = Field(ge=.09, le=.26)
    lift: float = Field(ge=.01, le=.105)
    stance: float = Field(ge=.7, le=1)
    lag: float = Field(ge=0, le=.5)


class Cues(Settings):
    stop: float
    splash: float
    lens: float
    peek: float
    click: float


class Grade(Settings):
    enabled: bool = True
    warmth: float = Field(default=.038, ge=-.5, le=.5)
    bloom: float = Field(default=.105, ge=0, le=1)
    vignette: float = Field(default=.07, ge=0, le=.7)
    grain: float = Field(default=.73, ge=0, le=10)
    droplets: float = Field(default=.89, ge=0, le=1)
    drop_center: list[float] = Field(default=[.54, .45], min_length=2, max_length=2)
    drop_radius: float = Field(default=.05, ge=0, le=.15)
    drop_duration: float = Field(default=1.06, ge=0, le=5)
    refraction: float = Field(default=1.0, ge=0, le=2)
    satellites: bool = True
    flash: float = Field(default=.48, ge=0, le=1)


class Cue(Settings):
    start: float = Field(ge=0)
    text: str = Field(min_length=1, max_length=250)


class Recipe(Settings):
    format: Literal["vagent.cinema/3"]
    title: str = Field(min_length=1, max_length=90)
    scene: Literal["after_rain"]
    seed: int = Field(ge=0, le=2**31-1)
    fps: Literal[24, 30]
    duration: float = Field(gt=0, le=30)
    width: int = Field(ge=320, le=3840, multiple_of=32)
    height: int = Field(gt=0)
    samples: int = Field(ge=1, le=512)
    groom: Coat
    light: Light
    camera: Lens
    weather: Weather
    gait: Gait
    events: Cues
    grade: Grade
    shots: list[Cue] = Field(min_length=1)
    asset_lock: str = Field(pattern="^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def verify_timing(self):
        e = self.events
        if not (e.stop > 1 and e.splash-e.stop >= .75 and e.lens-e.splash >= .25
                and e.peek-e.lens >= .8 and e.click-e.peek >= .85 and self.duration-e.click >= .15):
            raise ValueError("Leave time for braking, tail, lens, reveal and shutter in that order")
        if self.width*9 != self.height*16 or abs(self.duration*self.fps-self.frames) > 1e-6:
            raise ValueError("Expected 16:9 and an integral number of frames")
        marks = [s.start for s in self.shots]
        if marks[0] != 0 or marks != sorted(set(marks)) or marks[-1] >= self.duration:
            raise ValueError("Markers must begin at zero and increase inside the film")
        if any(not 0 <= x <= 1 for x in self.grade.drop_center):
            raise ValueError("Lens positions use fractions of the frame")
        return self

    @property
    def frames(self):
        return round(self.duration*self.fps)

    @property
    def lang(self):
        return "zh"

    def scene_key(self):
        """Exclude editorial changes and post FX. Include all rig dependencies used by Blender."""
        cfg = self.model_dump(exclude={"grade", "title", "shots"})
        scripts = [HERE/(f+".py") for f in (
            "movement", "blender_job", "optics", "lane", "water", "players", "atmosphere")]
        for directory, names in {
            "curly": ("kit", "cast", "felt", "feather", "film_stage", "studio", "water_scene", "reversal"),
            "giant_acorn_cycles": ("cinema_kit",), "v2": ("asset_loader", "assets"),
        }.items():
            scripts.extend(HERE.parent/directory/(f+".py") for f in names)
        return fingerprint([cfg, {str(p.relative_to(HERE.parent)): digest(p) for p in scripts}])


def read(path):
    return Recipe.model_validate_json(Path(path).read_bytes())
