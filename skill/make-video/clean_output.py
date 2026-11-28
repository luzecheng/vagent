"""Tidy finished episode folders: keep only the language script texts, one Chinese video, one English video and
publish_notes.md at the top of each folder; move every other file to the Trash.

    python3 clean_output.py <output folder or one episode folder>        # show the plan
    python3 clean_output.py <output folder or one episode folder> --go   # do it
"""
import subprocess
import sys
from pathlib import Path

ZH = ["robot2/robot2_portrait.mp4", "robot2_portrait.mp4", "story_portrait.mp4", "zh_shipinhao.mp4", "story_landscape.mp4"]
EN = ["robot2/robot2_en_portrait.mp4", "robot2_en_portrait.mp4", "robot2/robot2_en_landscape.mp4", "robot2_en_landscape.mp4", "story_en_landscape.mp4", "en_x_9x16.mp4", "story_en_portrait.mp4"]
GRACE_ZH = ["grace_portrait.mp4", "grace_zh/grace_portrait.mp4"]
GRACE_EN = ["grace_en_portrait.mp4", "grace_en/grace_en_portrait.mp4"]
SCRIPTS = ["script_zh.txt", "script_en.txt"]


def is_episode(d: Path) -> bool:
    return any((d / c).exists() for c in ZH + EN + GRACE_ZH + GRACE_EN + SCRIPTS + ["publish_notes.md"])


def clean(d: Path, go: bool) -> None:
    keep = [next((d / c for c in cands if (d / c).exists()), None) for cands in (ZH, EN, GRACE_ZH, GRACE_EN)]
    keep = [k for k in keep if k]
    keep += [d / c for c in SCRIPTS if (d / c).exists()]
    keep += ([d / "publish_notes.md"] if (d / "publish_notes.md").exists() else [])
    names = {k.name for k in keep}
    print(f"{d.name}: 保留 {[k.relative_to(d).as_posix() for k in keep]}")
    if not go:
        return
    for k in keep:                        # videos inside robot2/ come up to the folder's top level
        if k.parent != d:
            k.rename(d / k.name)
    files = [p for p in d.rglob("*") if p.is_file() and not (p.parent == d and p.name in names)]
    if files:
        subprocess.run(["trash", *map(str, files)], check=True)
    for sub in sorted((p for p in d.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(sub.iterdir()):        # folders left empty go too
            sub.rmdir()

if __name__ == "__main__":
    target, go = Path(sys.argv[1]), "--go" in sys.argv
    folders = [target] if is_episode(target) else sorted(p for p in target.iterdir() if p.is_dir() and is_episode(p))
    for d in folders:
        clean(d, go)
