import json

from vagent.run_manifest import sha256_file, update


def test_manifest_records_source_artifact_and_output_hashes(tmp_path):
    source = tmp_path / "script_zh.txt"
    source.write_text("原稿。\n", encoding="utf-8")
    output = tmp_path / "video.mp4"
    output.write_bytes(b"video")
    data = update(tmp_path, phase="render-complete", source_text=source.read_text(),
                  origin="test", renderer={"world": "color"},
                  artifacts=[source], outputs=[output])
    saved = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    assert saved["phase"] == "render-complete"
    assert saved["source_sha256"]
    assert saved["artifacts"][str(source)] == sha256_file(source)
    assert saved["outputs"][str(output)] == sha256_file(output)
    assert data["renderer"]["world"] == "color"
