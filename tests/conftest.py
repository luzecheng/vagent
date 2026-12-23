import pytest

from vagent.script import parse


@pytest.fixture(autouse=True)
def _no_personal_spoken_rules(tmp_path, monkeypatch):
    """Tests never read the user's own config/zh_spoken.yaml."""
    monkeypatch.setattr(parse, "SPOKEN_FILE", tmp_path / "no_zh_spoken.yaml")


@pytest.fixture
def reviewed_stub_media(monkeypatch):
    """For route tests using non-video byte strings in place of real renders."""
    from vagent import delivery
    from vagent.qa import video_review

    result = dict(status="passed", ok=True, provider="recorded", rounds=[{}, {}],
                  clean_passes_required=2, consecutive_clean_passes=2, md_path="review.md")
    monkeypatch.setattr(delivery, "require_video_review", lambda *a, **kw: result)
    monkeypatch.setattr(video_review, "ensure_video_review", lambda *a, **kw: result)
