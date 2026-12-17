from pathlib import Path
import pytest

from vagent.animation.v2 import critic, release
from vagent.animation.v2.cache import save, digest
from vagent.animation.v2.film import approved_hero


@pytest.mark.parametrize("err", ["crash", "verified", "filesystem", "success"])
def test_only_replace_delivery_after_checks(tmp_path, monkeypatch, err):
    (tmp_path / "build").mkdir()
    old = tmp_path / "film.mp4"
    old.write_bytes(b"original")
    caption = tmp_path / "notes.txt"
    caption.write_text("old notes")

    def render(root, phase, quick):
        assert root != tmp_path and phase == "film" and not quick
        (root / "notes.txt").write_text("new notes")
        candidate = root / "film.mp4"
        candidate.write_bytes(b"new")
        (root / "build/cache/frametest").write_bytes(b"keep")
        if err == "crash":
            raise RuntimeError("rendition failed")
        return candidate

    monkeypatch.setattr(critic, "critique", lambda root, movie: dict(findings=[dict(status=err)]))
    if err == "filesystem":
        replace = Path.replace

        def failure(self, other):
            if other == old:
                raise OSError("disk error")
            return replace(self, other)

        monkeypatch.setattr(Path, "replace", failure)
    if err == "success":
        assert release.publish(tmp_path, "film", render) == old
        assert old.read_bytes() == b"new" and caption.read_text() == "new notes"
    else:
        with pytest.raises((ValueError, RuntimeError, OSError)):
            release.publish(tmp_path, "film", render)
        assert old.read_bytes() == b"original" and caption.read_text() == "old notes"
    assert (tmp_path / "build/cache/frametest").read_bytes() == b"keep"


def test_failed_or_stale_hero_cannot_enter_full_film(tmp_path):
    scene = {"plan": dict(frames=270)}
    src = tmp_path / "build/slice"
    save(src / "scene.json", scene)
    save(src / "plan.json", scene)
    save(src / "job.json", {"key": "right"})
    save(src / "measurements.json", [11, 22])
    movie = tmp_path / "animation_v2_optimized_9s.mp4"
    movie.write_bytes(b"1")
    wav = src / "mix.wav"
    wav.write_bytes(b"reviewed")
    path = tmp_path / "animation_v2_qa_report.json"
    doc = dict(
        job_key="right",
        mix_sha256=digest(wav),
        measurements_sha256=digest(src / "measurements.json"),
        spec=dict(sha256=digest(movie)),
        acceptance=dict(gates={"ok": True}),
    )
    save(path, doc)
    assert approved_hero(tmp_path, scene)
    for change in ({"job_key": "wrong"}, {"acceptance": dict(gates={"ok": False})}):
        save(path, dict(doc, **change))
        assert not approved_hero(tmp_path, scene)
    save(path, doc)
    wav.write_bytes(b"changed")
    assert not approved_hero(tmp_path, scene)
