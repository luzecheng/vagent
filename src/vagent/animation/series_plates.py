"""Blender worker for a new, baked series scene. Never import episode scripts."""
import json
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from series_blender import apply_lookdev, configure, install_stage
from proof_blender import camera_patch


def main(path):
    job = json.loads(path.read_bytes())
    scene = bpy.context.scene
    if scene.frame_start != 1 or scene.frame_end != job["frames"]:
        raise ValueError(f"Expected Blender timeline 1–{job['frames']}")
    configure(scene, job["profile"], preview=job["preview"])
    install_stage(scene, job["profile"])
    if job.get("lookdev"):
        apply_lookdev(scene, job["lookdev"])
    scene.render.use_file_extension = True
    for n in job["samples"]:
        scene.frame_set(n + 1)
        scene.render.filepath = str(path.parent / f"{n:06}.jpg")
        patch = next((item["patch"] for item in job.get("adjustments", ())
                      if item["start"] <= n < item["end"]), {})
        with camera_patch(scene, patch):
            bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))
