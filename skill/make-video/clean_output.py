"""Tidy finished episode folders: keep only the language script texts, one Chinese video, one English video and
publish_notes.md at the top of each folder; move every other file to the Trash.

Optional ``--keep-audio`` also preserves episode-local reusable audio/timing files
(``build/voice*.wav``, ``build/voice_review_zh.json``, ``timeline*.json``) for instant re-renders
without re-running ``story.render``. Note that Vagent's global per-sentence TTS cache
(``<vagent>/.cache/tts/``) lives outside ``output/`` and is NEVER touched by this script.

    python3 clean_output.py <output folder or one episode folder>                 # show the plan
    python3 clean_output.py <output folder or one episode folder> --go            # tidy to deliverables only
    python3 clean_output.py <output folder or one episode folder> --go --keep-audio  # also keep voice*.wav + timeline*.json
"""
import subprocess
import sys
from pathlib import Path

ZH = ["robot2/robot2_portrait.mp4", "robot2_portrait.mp4", "story_portrait.mp4", "zh_shipinhao.mp4", "story_landscape.mp4"]
EN = ["robot2/robot2_en_portrait.mp4", "robot2_en_portrait.mp4", "robot2/robot2_en_landscape.mp4", "robot2_en_landscape.mp4", "story_en_landscape.mp4", "en_x_9x16.mp4", "story_en_portrait.mp4"]
GRACE_ZH = ["grace_portrait.mp4", "grace_zh/grace_portrait.mp4"]
GRACE_EN = ["grace_en_portrait.mp4", "grace_en/grace_en_portrait.mp4"]
SCRIPTS = ["script_zh.txt", "script_en.txt"]
AUDIO_TOP = ["timeline.json", "timeline_en.json"]
AUDIO_BUILD = {"voice.wav", "voice_en.wav", "voice_review_zh.json"}


def is_episode(d: Path) -> bool:
    return any((d / c).exists() for c in ZH + EN + GRACE_ZH + GRACE_EN + SCRIPTS + ["publish_notes.md"])


def _trash_paths(paths: list[Path]) -> None:
    for i in range(0, len(paths), 200):
        subprocess.run(["trash", *map(str, paths[i:i + 200])], check=True)


def clean(d: Path, go: bool, *, keep_audio: bool = False) -> None:
    keep = [next((d / c for c in cands if (d / c).exists()), None) for cands in (ZH, EN, GRACE_ZH, GRACE_EN)]
    keep = [k for k in keep if k]
    keep += [d / c for c in SCRIPTS if (d / c).exists()]
    keep += ([d / "publish_notes.md"] if (d / "publish_notes.md").exists() else [])
    names = {k.name for k in keep}

    # Preserve viral derivatives (15-25s highlight clips + high-CTR cover variants) if present
    deriv_src = d / "robot2" / "derivatives"
    deriv_dst = d / "derivatives"
    kept_derivs: list[Path] = []
    if deriv_src.is_dir():
        kept_derivs = [p for p in sorted(deriv_src.iterdir()) if p.is_file()]
    elif deriv_dst.is_dir():
        kept_derivs = [p for p in sorted(deriv_dst.iterdir()) if p.is_file()]

    kept_audio: list[Path] = []
    if keep_audio:
        for rel in AUDIO_TOP:
            p = d / rel
            if p.exists():
                kept_audio.append(p)
                names.add(p.name)
        build_dir = d / "build"
        if build_dir.is_dir():
            preserved_in_build = [build_dir / n for n in sorted(AUDIO_BUILD) if (build_dir / n).exists()]
            if preserved_in_build:
                kept_audio.extend(preserved_in_build)
                names.add("build")

    all_kept_display = [p.relative_to(d).as_posix() for p in keep + kept_audio]
    if kept_derivs:
        all_kept_display.append(f"derivatives/ ({len(kept_derivs)} files)")
    print(f"{d.name}: 保留 {all_kept_display}")
    if not go:
        return
    for k in keep:                        # videos inside robot2/ come up to the folder's top level
        if k.parent != d:
            k.rename(d / k.name)
    if deriv_src.is_dir() and kept_derivs:
        deriv_dst.mkdir(parents=True, exist_ok=True)
        for p in kept_derivs:
            p.rename(deriv_dst / p.name)
    # Trash heavy frame-cache directories directly (instant + avoids trashing thousands of PNGs one by one)
    heavy_dirs: list[Path] = []
    for sub in sorted(d.rglob("*")):
        if sub.is_dir() and (
            sub.name.startswith("three3d_cache_")
            or sub.name.startswith("three3d_stage_cache_")
            or sub.name.startswith("manim_cache_")
        ):
            if not any(sub.is_relative_to(hd) for hd in heavy_dirs):
                heavy_dirs.append(sub)
    if heavy_dirs:
        _trash_paths(heavy_dirs)

    keep_files: set[Path] = {d / k.name for k in keep}
    if deriv_dst.is_dir():
        for p in deriv_dst.iterdir():
            if p.is_file():
                keep_files.add(p)
    if keep_audio:
        for rel in AUDIO_TOP:
            if (d / rel).exists():
                keep_files.add(d / rel)
        for n in AUDIO_BUILD:
            if (d / "build" / n).exists():
                keep_files.add(d / "build" / n)

    rest = [p for p in sorted(d.rglob("*")) if p.is_file() and p not in keep_files]
    if rest:
        _trash_paths(rest)
    for sub in sorted((p for p in d.rglob("*") if p.is_dir()), reverse=True):
        try:
            sub.rmdir()
        except OSError:
            pass


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    target = Path(args[0])
    go = "--go" in flags
    keep_audio = "--keep-audio" in flags
    folders = [target] if is_episode(target) else sorted(p for p in target.iterdir() if p.is_dir() and is_episode(p))
    for d in folders:
        clean(d, go, keep_audio=keep_audio)
