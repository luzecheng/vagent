"""Reopen a candidate from disk, compare world transforms, and check the packed media."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def sample(scene):
    """All world matrices and shape weights, plus camera optics and every light."""
    bpy.context.view_layer.update()
    camera = scene.camera.data
    data = [scene.view_settings.exposure, camera.lens, camera.dof.focus_distance, camera.dof.aperture_fstop]
    for obj in sorted(scene.objects, key=lambda o: o.name):
        for row in obj.matrix_world:
            data.extend(row)
        if obj.type == "MESH" and obj.data.shape_keys:
            data.extend(k.value for k in obj.data.shape_keys.key_blocks[1:])
        if obj.type == "LIGHT":
            data.append(obj.data.energy)
    return np.asarray(data, dtype="f")


def packed_sha(media):
    return hashlib.sha256(media.packed_file.data).hexdigest() if media.packed_file else None


def check(work):
    job = json.loads((work / "job.json").read_text())
    info = json.loads((work / "baked.json").read_text())
    master = bpy.context.scene
    total = job["frames"]
    assert master.render.use_sequencer and (master.frame_start, master.frame_end) == (1, total)
    for s in bpy.data.scenes:
        assert (s.render.fps, s.render.fps_base, s.render.resolution_percentage) == (30, 1, 100)
        assert (s.render.resolution_x, s.render.resolution_y) == (1080, 1920)
    assert sorted((m.frame-1, m.name) for m in master.timeline_markers) == sorted(map(tuple, job["markers"]))
    seq = master.sequence_editor.strips
    audio, = [x for x in seq if x.type == "SOUND"]
    assert audio.content_start == 1 and audio.duration == total
    assert packed_sha(audio.sound) == job["audio_sha256"]
    if "portrait" in job:
        assert any(packed_sha(img) == job["portrait_sha256"] for img in bpy.data.images)
    parts = sorted((x for x in seq if x.type == "SCENE"), key=lambda x: x.content_start)
    assert len(seq) == len(parts)+1 and len(parts) == len(info["scenes"])
    start = 1
    maximum = 0.
    with np.load(work / "samples.npz", allow_pickle=False) as expected:
        for i, part in enumerate(parts):
            s = part.scene
            item = info["scenes"][s.name]
            assert part.scene_input == "CAMERA" and s.camera is not None
            assert part.content_start == s.frame_start == start == item["start"]
            start = s.frame_end+1
            assert start == part.content_end == item["end"]+1
            assert not part.content_trim_start and not part.content_trim_end
            for frame in item["samples"]:
                bpy.context.window.scene = s
                s.frame_set(frame+1)
                values = sample(s)
                delta = float(np.max(np.abs(values - expected[f"{i}_{frame}"])))
                assert delta < 1.e-4, (s.name, frame, delta)
                maximum = max(maximum, delta)
                bpy.context.window.scene = master
                master.frame_set(frame+1)
                assert abs(master.view_settings.exposure - float(values[0])) < 1.e-5
        assert start == total+1 and len(expected.files) == sum(len(x["samples"]) for x in info["scenes"].values())
    info.update(verified=True, frames=total, fps=30, packed_audio=True, audio_sha256=job["audio_sha256"],
                packed_photo="portrait" in job, max_sample_error=maximum,
                samples=sum(len(x["samples"]) for x in info["scenes"].values()),
                blender=bpy.app.version_string)
    (work / "checked.json").write_text(json.dumps(info, indent=2, ensure_ascii=False))
    print(f"Verified {total} frames on disk, {info['samples']} sampled poses, max error {maximum:.8g}")


if __name__ == "__main__":
    check(Path(sys.argv[-1]))
