"""Immutable, relocatable Blender asset releases. Uses the standard library only."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import wave

DEFAULT_CONFIG = Path(__file__).resolve().parents[4] / "examples/animation/curly-v2/assets.json"


def _sha(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _digest(files: dict) -> str:
    data = json.dumps(files, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def _file(root: Path, name: str) -> Path:
    path = root / name
    if (not name or Path(name).is_absolute() or ".." in Path(name).parts or
            path.resolve() != root.resolve() / name or not path.is_file()):
        raise ValueError(f"Missing or redirected asset {name}")
    return path


def _json(path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError(f"Duplicate field or asset ID in {path.name}")
        return obj
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique)


def _write(path, doc):
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def _validate(doc):
    if doc["format"] != "vagent.assets/2" or not re.fullmatch(r"\d+\.\d+\.\d+", doc["version"]):
        raise ValueError("Expected vagent.assets/2 and a three-component version")
    if doc["model"] != "models/CurlyStudio.blend":
        raise ValueError("Unexpected model path")
    records = doc["assets"]
    for name, record in records.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*", name):
            raise ValueError(f"Invalid asset ID {name}")
        if name.startswith("character.") and not all(
                record.get(k) for k in ("rig", "materials", "wool", "proportions", "expressions", "actions")):
            raise ValueError(f"Incomplete character {name}")
    for role, name in doc["characters"].items():
        if name not in records or not name.startswith("character."):
            raise ValueError(f"Unknown character binding {role}")
    if len(set(doc["characters"].values())) != len(doc["characters"]):
        raise ValueError("Duplicate character binding")


def verify(library: Path, expected_digest: str | None = None) -> dict:
    """Verify every registered byte. An episode can also pin the entire release."""
    library = Path(library)
    try:
        lock = _json(_file(library, "assets.lock.json"))
        files = lock["files"]
        digest = _digest(files)
        if digest != lock["digest"] or (expected_digest is not None and digest != expected_digest):
            raise ValueError("Asset release digest mismatch")
        doc = _json(_file(library, "registry.json"))
        _validate(doc)
        sounds = {k[6:]: v["file"] for k, v in doc["assets"].items() if k.startswith("sound.")}
        if not sounds or set(files) != {"registry.json", doc["model"], *sounds.values()}:
            raise ValueError("Incomplete asset lock")
        if doc["model_sha256"] != files[doc["model"]]:
            raise ValueError("Model version mismatch")
        for key, sha in files.items():
            if _sha(_file(library, key)) != sha:
                raise ValueError(f"Asset changed since registration: {key}")
    except (TypeError, KeyError, AttributeError, OSError) as exc:
        raise ValueError(f"Invalid asset release: {exc}") from exc
    return dict(digest=digest, version=doc["version"], ids=list(doc["assets"]),
                characters=doc["characters"], sounds=sounds, model=doc["model"])


def resolve(library: Path, asset_id: str, *, version: str, digest: str | None = None) -> dict:
    """Look up a model collection, lighting rig or dry sound by versioned ID."""
    library = Path(library)
    manifest = verify(library, digest)
    if version != manifest["version"] or asset_id not in manifest["ids"]:
        raise ValueError(f"Unknown asset {asset_id}@{version}")
    record = _json(library / "registry.json")["assets"][asset_id]
    return dict(record, id=asset_id, version=version, path=library / record.get("file", manifest["model"]))


def register(baseline: Path, library: Path, config: Path | None = None) -> dict:
    """Publish once. Different bytes or versions must use a new release directory."""
    baseline, library = Path(baseline), Path(library)
    doc = _json(Path(config or DEFAULT_CONFIG))
    _validate(doc)
    hashes = _json(_file(baseline, "manifest.json"))["files"]

    def source(name):
        path = _file(baseline, name)
        if hashes.get(name) != _sha(path):
            raise ValueError(f"Baseline mismatch: {name}")
        return path

    library.parent.mkdir(parents=True, exist_ok=True)
    if library.is_symlink():
        raise ValueError("Refusing a redirected library")
    records = doc["assets"]
    groups = _json(source("assets/collections.json"))
    for asset in records.values():
        if "collection" in asset:
            group = groups.get(asset["collection"], {})
            if group.get("objects") != asset["objects"] or asset["root"] not in group.get("roots", []):
                raise ValueError(f"Collection drift: {asset['collection']}")
    model = source("assets/CurlyStudio.blend")
    if doc["model_sha256"] != hashes["assets/CurlyStudio.blend"]:
        raise ValueError("The model is not the configured edition")
    score = _json(source("build/sound.json"))
    files = {doc["model"]: model}
    for cue in score["cues"]:
        # Score layers can share the same cue name. Keep every independent take.
        key = "sound." + cue["name"]
        serial = 1
        while key in records:
            serial += 1
            key = f"sound.{cue['name']}_{serial}"
        audio = source(cue["asset"])
        name = "sounds/" + audio.name
        if name in files:
            raise ValueError(f"Duplicate source {name}")
        with wave.open(str(audio), "rb") as wav:
            if wav.getparams()[:4] != (1, 3, score["rate"], cue["samples"]):
                raise ValueError(f"Unexpected WAV metadata {name}")
        files[name] = audio
        records[key] = dict(file=name, take=serial, cue=cue["name"], label=cue["label"],
                            kind=cue["kind"], samples=cue["samples"], rate=score["rate"])
    _validate(doc)
    with TemporaryDirectory(dir=library.parent) as tmp:
        stage = Path(tmp) / "release"
        for name, path in files.items():
            dest = stage / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, dest)
        _write(stage / "registry.json", doc)
        checks = {name: _sha(stage / name) for name in [*files, "registry.json"]}
        _write(stage / "assets.lock.json", dict(files=checks, digest=_digest(checks)))
        result = verify(stage)
        if library.exists() and (not library.is_dir() or any(library.iterdir())):
            return verify(library, result["digest"])
        stage.rename(library)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    print(json.dumps(register(args.baseline, args.library, args.config), indent=2))
