"""EDL in 30 Hz source frames. The first range contains the animated title."""

import hashlib
from pathlib import Path

RANGES = ((0, 75), (448, 932))


def indices():
    return [i for a, b in RANGES for i in range(a, b)]


def cache(build):
    key = hashlib.sha256((build / "timeline.json").read_bytes())
    for name in (
        "scene",
        "cast",
        "valley",
        "kit",
        "river",
        "windcoat",
        "forest_light",
        "whitewater",
        "cinema",
    ):
        key.update(Path(__file__).with_name(name + ".py").read_bytes())
    return build / "native" / key.hexdigest()[:12]
