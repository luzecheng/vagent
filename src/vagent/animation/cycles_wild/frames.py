"""One clock for animation, sound, PC2 and the editor. Cuts always start on a fresh sample."""

from pathlib import Path
import math, json, hashlib, os

PILOT = ((848, 916), (1064, 1116), (1644, 1706))


def exposure(plan):
    assert plan["fps"] == 30
    for n, line in enumerate(plan["lines"]):
        start = math.ceil(line["start"] * 30) if n else 0
        end = math.ceil(line["until"] * 30) if n < len(plan["lines"]) - 1 else plan["frames"]
        step = 1 if line["action"] in ("chase", "run", "fall", "warn") else 2
        for i in range(start, end, step):
            yield i, min(end - i, step)


def pilot(i):
    return any(a <= i < b for a, b in PILOT)


def folder(build, plan):
    key = hashlib.sha256(json.dumps(plan, sort_keys=True).encode())
    for name in ["kit", "river", "valley", "cast", "scene", "frames"]:
        key.update(Path(__file__).with_name(name + ".py").read_bytes())
    key.update(os.getenv("WILD_SAMPLES", "3").encode())
    key.update(b"native" if os.getenv("WILD_NATIVE") == "1" else b"half")
    return build / "frames" / key.hexdigest()[:12]
