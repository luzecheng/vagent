from vagent.animation.v2.cache import image_key, record, save, digest, valid, fingerprint


def test_cache_has_separate_asset_code_config_and_preview_dependencies(tmp_path):
    src = tmp_path / "scene.py"
    src.write_text("one")

    def key(scene=1, model="1", width=540):
        return image_key({"shot": scene}, model, {"width": width}, [src])

    first = key()
    assert len({first, key(scene=2), key(model="2"), key(width=180)}) == 4
    src.write_text("two")
    assert first != key()


def test_recover_partial_corrupt_and_wrong_version(tmp_path):
    path, jpg = record(tmp_path, 2)
    jpg.write_bytes(b"complete frame")
    assert not valid(tmp_path, 2, "a", 1080)
    data = dict(
        frame=2, key="a", size=[1080, 1920], sha256=digest(jpg), measurement={}, metrics_hash=fingerprint({})
    )
    save(path, data)
    assert valid(tmp_path, 2, "a", 1080)
    assert not valid(tmp_path, 2, "b", 1080)
    assert not valid(tmp_path, 2, "a", 540)
    save(path, data | {"measurement": {"wrong": 1}})
    assert not valid(tmp_path, 2, "a", 1080)
    save(path, data)
    jpg.write_bytes(b"changed frame")
    assert not valid(tmp_path, 2, "a", 1080)
