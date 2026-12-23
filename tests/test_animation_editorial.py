"""Do not equate 'technically good' or 'keep this crop' with worth delivering."""

from copy import deepcopy

import pytest
from vagent import delivery
from vagent.animation import editorial as ed, series, series_render
from vagent.animation.v2.cache import digest, save
from vagent.cli import main


def staged(p, *, duration=72, request=None):
    doc = series.create(p, "curly", 11, title="多一把椅子", short_request=request)
    board = series.read(doc)
    board.update(duration=duration, premise="替空椅拍照的松鼠第一次走进了全家福。")
    for i, (text, result) in enumerate(
        [
            ("客人不断加椅子", "只剩镜头后的卷卷站着"),
            ("卷卷缩小椅子", "大家全挤成一排"),
            ("啾啾抽出自己的椅子", "队伍突然散了"),
            ("客人把椅子围成一个圈", "镜头朝向圆心的摄影师"),
            ("卷卷躲回三脚架后", "全家跟着转过来"),
            ("小鸭去按定时", "镜头前空出一个位置"),
            ("卷卷犹豫着坐下", "大家把卷卷挤到中间"),
            ("小鸭背向镜头看照片", "照片背面写满了家人的名字"),
        ]
    ):
        if i % 2 == 0:
            ref = board["shots"][i // 2]
        row = dict(ref, id=f"s{i}", start=duration * i / 8, text=text, result=result, bridge="接上个动作")
        if not i:
            shots = []
        shots.append(row)
    board["shots"] = shots
    save(doc, board)
    return board


def point(shot, why):
    return dict(shot=shot, why=why)


def vote(role):
    viewer = role == "viewer"
    return {
        "verdict": "advance",
        "hook": point("s0", "奇怪，摄影师没有椅子" if viewer else "开场的椅子数让人误以为少算了客人"),
        "turns": [
            point("s2", "我以为小鸭要走却是让位" if viewer else "小鸭主动放弃座位打破了拥挤的队形"),
            point("s4", "原来全家在等松鼠加入" if viewer else "队形跟着摄影师转，目标从摆好座位变为邀请他"),
        ],
        "payoff": point("s6", "最怕入镜的家伙占据正中" if viewer else "紧张的摄影师在家人包围中第一次坐定"),
        "return": point("s7", "我还想看小鸭替别人出主意" if viewer else "下一次被照顾的人又会是谁"),
        "novelty": "换个道具也替代不了座位与家庭成员的关系",
        "alternative": "如果把小鸭留在画外会变得伤感" if viewer else "让卷卷坚持站在后排会损失被接纳的回收",
        "change": "保留挤进中间的瞬间" if viewer else "让最后一把椅子多留一拍再转头",
    }


def reviews(p):
    return dict(ed.evaluate(p, template=True), story=vote("story"), viewer=vote("viewer"))


def submit(p, data, stage="script"):
    path = p / "input.json"
    save(path, data)
    return ed.evaluate(p, stage, submit=path)["status"]


def preview(p, board):
    (p / "scene.blend").write_bytes(b"scene")
    build = p / "build/series"
    build.mkdir(parents=True, exist_ok=True)
    movie = build / "preview.mp4"
    movie.write_bytes(b"preview")
    save(build / "preview.json", dict(version=series_render._version(p, board), movie=digest(movie)))
    series_render.record_review(p, board, "小鸭搬开椅子后整排人都转向松鼠。")


def observed(p, stage):
    data = ed.evaluate(p, stage, template=True)
    v = data["viewing"]
    v["verdict"] = "advance"
    for target, number, why in zip(
        [v["hook"], *v["turns"], v["payoff"], v["return"]],
        (45, 470, 960, 1400, 1530),
        (
            "空位让我以为还有客人",
            "小鸭突然让位打断原来队形",
            "全家追着镜头转向卷卷",
            "卷卷被挤在中间反而笑了",
            "小鸭下次还会帮谁圆梦",
        ),
    ):
        target.update(frame=number, why=why)
    v["change"] = "留出松鼠犹豫的一拍，让观众先猜到邀请"
    if stage == "final":
        v["sound"] = dict(frame=1450, why="入座之后才听见快门和相纸滑出的声音")
    return data


def ready(p, monkeypatch):
    monkeypatch.setattr(series_render, "verify_video", lambda *args: None)
    board = staged(p)
    assert submit(p, reviews(p)) == "advance"
    preview(p, board)
    assert submit(p, observed(p, "preview"), "preview") == "advance"
    film = p / "animation_zh.mp4"
    film.write_bytes(b"master")
    save(p / "rendered.json", board)
    save(
        p / "review.json",
        dict(
            file=film.name,
            sha256=digest(film),
            decoded=True,
            candidate_review={"decision": {"status": "keep"}},
        ),
    )
    (p / "publish_notes.md").write_text("真实文案")
    return board, film


def test_first_pass_readonly_and_repetition(tmp_path, capsys):
    p = tmp_path / "Curly-11"
    staged(p, duration=21)
    assert main(["animation", "editorial", str(p)]) == 1
    assert "退回" not in capsys.readouterr().out and not (p / "build").exists()
    data = reviews(p)
    data["responses"] = {}
    assert submit(p, data) == "needs_review"
    script = series.read(p / "animation.json")
    data["responses"] = {"short_episode": point("s6", script["shots"][6]["result"])}
    assert submit(p, data) == "needs_review"
    data["responses"] = {"short_episode": point("s6", "主动让位引出回邀，尾声不再重复空椅笑点")}
    assert submit(p, data) == "advance"
    other = tmp_path / "Curly-short"
    staged(other, duration=18, request="给我做一支独立短篇")
    assert not ed.evaluate(other)["risks"]
    assert ed.evaluate(other)["status"] == "needs_review"
    assert submit(other, reviews(other)) == "advance"
    story = series.read(other / "animation.json")
    del story["short_request"]
    save(other / "animation.json", story)
    with pytest.raises(ValueError, match="原话"):
        ed.evaluate(other)


@pytest.mark.parametrize(
    "defect", ["copied", "duplicate", "disagree", "rewrite", "uncertain", "same_shot", "outside"]
)
def test_whole_story_evidence(tmp_path, defect):
    board = staged(tmp_path)
    data = reviews(tmp_path)
    v = data["viewer"]
    if defect == "copied":
        v["return"]["why"] = board["shots"][-1]["text"]
    elif defect == "duplicate":
        data["viewer"] = deepcopy(data["story"])
    elif defect == "disagree":
        v["verdict"] = "rewrite"
    elif defect == "rewrite":
        v["verdict"] = data["story"]["verdict"] = "rewrite"
    elif defect == "uncertain":
        v["verdict"] = "uncertain"
    else:
        v["turns"][1]["shot"] = "s2" if defect == "same_shot" else "s88"
        with pytest.raises(ValueError):
            submit(tmp_path, data)
        return
    assert submit(tmp_path, data) == ("rewrite" if defect == "rewrite" else "needs_review")
    report = tmp_path / "build/editorial/script.json"
    save(report, dict(series.read(report), status="advance"))
    with pytest.raises(ValueError, match="待审"):
        ed.require(tmp_path, board, "script")


def test_ai_offline_and_qualified_advance(tmp_path, monkeypatch):
    staged(tmp_path)

    def offline(*a):
        raise ValueError("模型不可用")

    monkeypatch.setattr(ed, "_ai", offline)
    assert ed.evaluate(tmp_path, ai=True)["status"] == "needs_review"
    monkeypatch.setattr(ed, "_ai", lambda *args: dict(viewer=vote("viewer"), story=vote("story")))
    assert ed.evaluate(tmp_path, ai=True)["status"] == "advance"
    assert ed.evaluate(tmp_path)["source"] == "local_ai"


def test_cannot_skip_script_or_viewing_via_python(tmp_path, monkeypatch):
    attempts = []

    def unavailable(*a):
        attempts.append(True)
        raise ValueError("模型不可用")

    monkeypatch.setattr(ed, "_ai", unavailable)
    board = staged(tmp_path)
    (tmp_path / "scene.blend").write_bytes(b"setup")
    with pytest.raises(ValueError, match="整集剧本待审"):
        series_render.produce(tmp_path, board, preview=True)
    assert attempts == [True]
    assert submit(tmp_path, reviews(tmp_path)) == "advance"
    preview(tmp_path, board)
    with pytest.raises(ValueError, match="静音预演待审"):
        series_render.produce(tmp_path, board)
    review = observed(tmp_path, "preview")
    review["viewing"]["turns"][1]["frame"] = 2000
    with pytest.raises(ValueError, match="超出"):
        submit(tmp_path, review, "preview")


def test_delivery_needs_exact_master_and_sound(reviewed_stub_media, tmp_path, monkeypatch):
    p = tmp_path / "episode"
    board, film = ready(p, monkeypatch)
    monkeypatch.setattr(delivery, "_check_movie", lambda *a: None)
    with pytest.raises(ValueError, match="成片待审"):
        delivery.finalize(p, movies={"zh": film}, dry_run=True)
    final = observed(p, "final")
    invalid = deepcopy(final)
    del invalid["viewing"]["sound"]
    with pytest.raises(ValueError, match="声音"):
        submit(p, invalid, "final")
    assert submit(p, final, "final") == "advance"
    assert delivery.finalize(p, dry_run=True)
    film.write_bytes(b"second master")
    save(p / "review.json", dict(file=film.name, sha256=digest(film), decoded=True))
    with pytest.raises(ValueError, match="过期"):
        delivery.finalize(p, dry_run=True)
    assert not (tmp_path / "视频成品").exists()


@pytest.mark.parametrize("change", ["edit", "scene", "movie", "history", "observations", "rendered"])
def test_stale_chain_stops_direct_delivery(reviewed_stub_media, tmp_path, change, monkeypatch):
    p = tmp_path / "Curly-test"
    board, film = ready(p, monkeypatch)
    assert submit(p, observed(p, "final"), "final") == "advance"
    if change == "edit":
        save(p / "animation.json", dict(board, duration=73))
    elif change == "scene":
        (p / "scene.blend").write_bytes(b"new scene")
    elif change == "movie":
        (p / "build/series/preview.mp4").write_bytes(b"new preview")
    elif change == "history":
        save(tmp_path / "Curly-other/rendered.json", dict(board, episode=8))
    elif change == "observations":
        series_render.record_review(p, board, "改变了对于角色反应的观察")
    else:
        save(p / "rendered.json", dict(board, production="legacy"))
    with pytest.raises(ValueError, match="过期|一致|静音预演"):
        delivery.finalize(p, movies={"zh": film}, dry_run=True)


def test_cached_bad_ai_response_is_readable_but_never_approved(tmp_path, monkeypatch):
    board = staged(tmp_path)
    calls = []

    def invalid(*a):
        calls.append(True)
        return {"story": {"verdict": "advance"}, "viewer": vote("viewer")}

    monkeypatch.setattr(ed, "_ai", invalid)
    for _ in range(2):
        with pytest.raises(ValueError, match="待审"):
            ed.before_preview(tmp_path, board)
    assert ed.evaluate(tmp_path)["status"] == "needs_review"
    assert calls == [True]


def test_preview_and_final_cannot_reuse_another_film(tmp_path, monkeypatch):
    board, movie = ready(tmp_path, monkeypatch)
    final = observed(tmp_path, "final")
    assert submit(tmp_path, final, "final") == "advance"
    with pytest.raises(ValueError, match="版本不符"):
        ed.require(tmp_path, board, "final", movie=movie.with_name("wrong.mp4"))

    def mismatch(*a):
        raise ValueError("帧数不一致")

    monkeypatch.setattr(series_render, "verify_video", mismatch)
    with pytest.raises(ValueError, match="帧数"):
        delivery.finalize(tmp_path, dry_run=True)


def test_script_automatically_reviewed_and_reused_once(tmp_path, monkeypatch):
    board = staged(tmp_path)
    calls = []

    def backend(*a):
        calls.append(True)
        return {role: vote(role) for role in ed.ROLES}

    monkeypatch.setattr(ed, "_ai", backend)
    ed.before_preview(tmp_path, board)
    ed.before_preview(tmp_path, board)
    assert len(calls) == 1
    board["duration"] = 73
    save(tmp_path / "animation.json", board)
    ed.before_preview(tmp_path, board)
    assert len(calls) == 2


def test_two_cuts_of_same_event_do_not_prove_escalation(tmp_path):
    staged(tmp_path)
    data = reviews(tmp_path)
    data["story"]["turns"][1]["shot"] = "s3"
    with pytest.raises(ValueError, match="escalation"):
        submit(tmp_path, data)


def test_do_not_reroll_a_rewrite_and_preserve_original_opinions(tmp_path, monkeypatch):
    board = staged(tmp_path)
    calls = []

    def backend(*_):
        calls.append(True)
        return {
            role: dict(vote(role), verdict="rewrite" if len(calls) == 1 else "advance") for role in ed.ROLES
        }

    monkeypatch.setattr(ed, "_ai", backend)
    first = ed.evaluate(tmp_path, ai=True)
    assert first["status"] == "rewrite"
    assert ed.evaluate(tmp_path, ai=True) == first
    assert len(calls) == 1
    board["shots"][3]["result"] = "镜头被转向不敢坐下的卷卷"
    save(tmp_path / "animation.json", board)
    assert ed.evaluate(tmp_path, ai=True)["status"] == "advance"
    assert len(calls) == 2
    history = list((tmp_path / "build/editorial/history").glob("script-*.json"))
    assert len(history) == 1 and series.read(history[0]) == first
