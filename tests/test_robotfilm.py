"""Robot story film: stations (props placed along the road) and the robot's footing on them."""
import types
from pathlib import Path

import numpy as np
from PIL import Image

from robotfilm.robot_story import Film
from story.render import FPS


def _props_sheet(path):
    """Nine plain white blocks on black, 3 x 3, the sixth one wide like a staircase."""
    a = np.zeros((900, 1600, 3), np.uint8)
    for k in range(9):
        r, c = divmod(k, 3)
        w = 360 if k == 5 else 160
        x0, y0 = 120 + c * 520, 80 + r * 300
        a[y0:y0 + 160, x0:x0 + w] = 255
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(a).save(path)


def _film(tmp_path, beats):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    shots, t = [], 0.0
    for i, d in enumerate((9.0, 6.0), 1):
        shots.append({"id": i, "start": t, "end": t + d, "voice_end": t + d - 0.3})
        t += d
    mod = types.SimpleNamespace(BEATS=beats, MACHINE=None,
                                PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"])
    return Film(tmp_path, {"duration": t, "shots": shots}, 1080, 1920, mod, "zh", svg_diagrams=False)


def test_the_robot_never_climbs_stairs_that_are_not_shown(tmp_path):
    # up the stairs in shot 1, down the far side in shot 2: the robot gets to the top while shot 1 is still on
    film = _film(tmp_path, {
        1: dict(walk=99, stations=[("stairs", 0, 250, {"left_at": 0.6, "climb": True, "key": "up"})]),
        2: dict(walk=99, stations=[("stairs", 0, 250, {"after": "up", "climb": True, "flip": True, "overlap": 80})]),
    })
    on_down = 0
    for f in range(int(film.tl["duration"] * FPS)):
        t = f / FPS
        for st in film.stations:
            if not st.get("climb"):
                continue
            left = st["x"] - st["w"] / 2 - film.trav(t)
            if 0 <= (film.hip_x - left) / st["w"] <= 1:          # the robot is standing on this one
                on_down += st.get("flip", False) and t < film.shots[1]["start"]
                assert st["t_in"] <= t <= st["t_out"], (t, st["name"], st["t_in"], st["t_out"])
    assert on_down, "the test should have the robot on the down stairs during shot 1"


def _talky_film(tmp_path, *, steady_camera=True):
    """Shot 1 talks, 2 walks in then talks, 3 talks, 4 is a quote shot."""
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    shots, t = [], 0.0
    for i, d in enumerate((5.0, 6.0, 4.0, 5.0), 1):
        s = {"id": i, "start": t, "end": t + d, "voice_end": t + d - 0.3}
        if i == 4:
            s["quote"] = "金句"
        shots.append(s)
        t += d
    mod = types.SimpleNamespace(BEATS={2: dict(walk=1.5)}, MACHINE=None, STEADY_CAMERA=steady_camera,
                                PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"])
    return Film(tmp_path, {"duration": t, "shots": shots}, 1080, 1920, mod, "zh", svg_diagrams=False)


def test_camera_moves_smoothly_and_never_shows_past_the_frame(tmp_path):
    film = _talky_film(tmp_path)
    zs = [film.zoom(f / FPS) for f in range(int(film.tl["duration"] * FPS))]
    assert min(zs) >= 1.0
    assert max(zs) > 1.04, "the camera should push in while the robot talks"
    assert max(abs(b / a - 1) for a, b in zip(zs, zs[1:])) < 0.03, "no jumps at shot changes"
    heads = [_on_screen(film, f / FPS, film.hip_x, film.ground - film.height) for f in range(len(zs))]
    assert max(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(heads, heads[1:])) < 40 * film.u, "the robot glides"


def test_camera_is_closest_on_quotes(tmp_path):
    film = _talky_film(tmp_path, steady_camera=False)
    s4 = film.shots[3]
    talk_peaks = [film.zoom(s["end"] - 1e-3) for s in film.shots[:3]]
    assert film.zoom(s4["end"] - 1e-3) > max(talk_peaks)


def test_sky_words_are_bigger_on_a_phone(tmp_path):
    from robotfilm.fx import label_scale
    film = _talky_film(tmp_path)
    wide = types.SimpleNamespace(portrait=False)
    assert label_scale(film) >= 1.5 and 1.2 <= label_scale(wide) < label_scale(film)


def _frame(film, t):
    import cairo
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, film.W, film.H)
    film.draw(cairo.Context(surf), t)
    surf.flush()
    return np.ndarray((film.H, film.W, 4), np.uint8, surf.get_data()).astype(int)[..., :3].sum(2)


def _on_screen(film, t, x, y):
    """Where a point of the world (unzoomed frame coordinates) is on screen with the camera at t."""
    z, ax, ay = film.camera(t)
    return int(ax + x * z), int(ay + y * z)


def _lit_film(tmp_path, glow):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    shots = [{"id": 1, "start": 0.0, "end": 6.0, "voice_end": 5.7, "subs": []}]
    opts = {"glow": (1.0, 0.6, 0.25)} if glow else {}
    mod = types.SimpleNamespace(BEATS={1: dict(stations=[("a", 0.7, 150, opts)])}, MACHINE=None, SOLID_PROPS=True,
                                PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"])
    return Film(tmp_path, {"duration": 6.0, "shots": shots}, 1080, 1920, mod, "zh", "color", svg_diagrams=False)


def test_robot_and_props_cast_soft_shadows(tmp_path):
    film = _lit_film(tmp_path, glow=False)
    img = _frame(film, 3.0)
    x, y = _on_screen(film, 3.0, film.hip_x + film.height * 0.1, film.ground + 5 * film.u)   # beside the feet
    ground = img[y, int(film.W * 0.05)]
    assert img[y, x] < ground - 6, "shadow under the robot's feet"


def test_glowing_props_light_the_ground_around_them(tmp_path):
    lit, plain = _frame(_lit_film(tmp_path, True), 3.0), _frame(_lit_film(tmp_path / "b", False), 3.0)
    film = _lit_film(tmp_path, True)
    x, y = _on_screen(film, 3.0, film.W * 0.7 + 110 * film.u, film.ground + 14 * film.u)   # beside the prop
    assert lit[y, x] > plain[y, x] + 10


def test_street_lamps_light_a_pool_on_the_ground():
    from robotfilm.world import World
    import cairo

    def render(pool):
        w = World(1080, 1920, palette="color")
        w.c = {**w.c, "lamp_pool": pool}
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
        w.draw(cairo.Context(surf), 0.0, 0.0)
        surf.flush()
        return w, np.ndarray((1920, 1080, 4), np.uint8, surf.get_data()).astype(int)[..., :3].sum(2)

    w, lit = render(0.16)
    _, dark = render(0.0)
    y = int(w.horizon + 8 * w.u)
    lamp_x = [x for wx in w.props.lamps for x in w.props._on_screen(wx, 0.0, 1080, 100) if 100 < x < 900]
    assert lamp_x, "a lamp should be on screen at travel 0"
    head = int(lamp_x[0] + 34 * w.s)
    assert lit[y, head] > dark[y, head] + 8
    assert World(1080, 1920, palette="color").c.get("lamp_pool", 0) > 0, "the colour night has lamp pools"


def _prop_film(tmp_path, opts=None, beat=None):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    shots = [{"id": 1, "start": 0.0, "end": 6.0, "voice_end": 5.7, "subs": []}]
    b = {"stations": [("a", 0.7, 150, opts or {})], **(beat or {})}
    mod = types.SimpleNamespace(BEATS={1: b}, MACHINE=None, SOLID_PROPS=True,
                                PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"])
    return Film(tmp_path, {"duration": 6.0, "shots": shots}, 1080, 1920, mod, "zh", "color", svg_diagrams=False)


def test_swaying_props_move_in_the_wind(tmp_path):
    still = _prop_film(tmp_path, {})
    sway = _prop_film(tmp_path / "s", {"sway": True})
    x0, y0 = _on_screen(sway, 3.0, sway.W * 0.7 - 160 * sway.u, sway.ground - 150 * sway.u)
    x1, y1 = _on_screen(sway, 3.0, sway.W * 0.7 + 160 * sway.u, sway.ground - 60 * sway.u)
    box = lambda img: img[y0:y1, x0:x1]
    # the same moment with and without wind: everything else in the frame is identical
    tilt = lambda t: np.abs(box(_frame(sway, t)) - box(_frame(still, t))).sum()
    a, b = tilt(3.0), tilt(4.1)
    assert a > 1000 and b > 1000 and a != b, "it leans, and by a different amount as time goes on"


def test_smoke_rises_above_a_prop(tmp_path):
    plain, smoky = _prop_film(tmp_path, {}), _prop_film(tmp_path / "s", {"smoke": True})
    x0, y0 = _on_screen(smoky, 3.0, smoky.W * 0.7 - 80 * smoky.u, smoky.ground - 420 * smoky.u)
    x1, y1 = _on_screen(smoky, 3.0, smoky.W * 0.7 + 80 * smoky.u, smoky.ground - 170 * smoky.u)
    assert _frame(smoky, 3.0)[y0:y1, x0:x1].sum() > _frame(plain, 3.0)[y0:y1, x0:x1].sum()


def test_the_robot_can_hold_a_prop(tmp_path):
    plain = _prop_film(tmp_path)
    holding = _prop_film(tmp_path / "h", beat={"hold": ("b", 60)})
    from robotfilm.fx import joints
    hx, hy = plain.hand(joints(plain, plain.pose(3.0)))
    x0, y0 = _on_screen(plain, 3.0, hx - 50 * plain.u, hy - 80 * plain.u)
    x1, y1 = _on_screen(plain, 3.0, hx + 50 * plain.u, hy + 20 * plain.u)
    assert np.abs(_frame(holding, 3.0)[y0:y1, x0:x1] - _frame(plain, 3.0)[y0:y1, x0:x1]).sum() > 1000


def test_fireflies_drift_over_the_grass():
    from robotfilm.world import World
    import cairo

    def render(n, t):
        w = World(1080, 1920, palette="color")
        w.c = {**w.c, "fireflies": n}
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
        w.draw(cairo.Context(surf), 0.0, t)
        surf.flush()
        return w, np.ndarray((1920, 1080, 4), np.uint8, surf.get_data()).astype(int)[..., :3].sum(2)

    w, on = render(40, 2.0)
    _, off = render(0, 2.0)
    band = slice(int(w.horizon - 260 * w.u), int(w.horizon))
    assert on[band].sum() > off[band].sum()
    assert World(1080, 1920, palette="color").c.get("fireflies", 0) > 0, "the colour night has fireflies"



def test_the_robot_stands_on_the_left_third_line():
    import robotfilm.robot_story as rs
    assert rs.ROBOT_X == 0.38


def test_secondary_actor_is_rendered_with_independent_pose_and_position(tmp_path):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    _props_sheet(tmp_path / "base/robot2/frames/道具图_v1.png")
    shots = [{"id": 1, "start": 0.0, "end": 6.0, "voice_end": 5.7, "subs": []}]
    base = types.SimpleNamespace(BEATS={1: dict(actions=[{"pose": "point", "duration": 4}])}, MACHINE=None,
                                 PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"])
    pair = types.SimpleNamespace(BEATS={1: dict(
        actions=[{"pose": "point", "duration": 4}],
        actors={"girl": {"x": 0.68, "pose": "wave"}})}, MACHINE=None,
                                  PROPS=base.PROPS, ACTORS={
                                      "ben": {"x": 0.38, "scale": 1.0},
                                      "girl": {"x": 0.68, "scale": 0.86, "flip": True,
                                               "accent": (0.2, 0.6, 1.0)},
                                  }, PRIMARY_ACTOR="ben")
    film = Film(tmp_path, {"duration": 6.0, "shots": shots}, 1080, 1920, pair, "zh", "color", svg_diagrams=False)
    assert set(film.actor_specs) == {"ben", "girl"}
    assert np.abs(_frame(film, 3.0) - _frame(Film(tmp_path / "base", {"duration": 6.0, "shots": shots},
                                                   1080, 1920, base, "zh", "color", svg_diagrams=False), 3.0)).sum() > 1000


def test_shot_sizes_change_and_quotes_get_a_close_up(tmp_path):
    film = _talky_film(tmp_path, steady_camera=False)
    size = [film.camera(s["end"] - 1e-3)[0] for s in film.shots]
    assert size[1] < 1.2, "a shot that arrives somewhere ends wide enough to show the place"
    assert size[3] >= 2.0, "the quote shot is a close-up"
    assert any(1.4 <= z < 2.0 for z in size), "there are half-body shots"
    names = [film.shot_size(i) for i in range(len(film.shots))]
    assert all(not (a == b == c) for a, b, c in zip(names, names[1:], names[2:])), names


def test_sky_words_stay_put_while_the_camera_moves():
    import cairo
    from robotfilm.fx import label
    film = types.SimpleNamespace(portrait=True, u=1.0)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
    cr = cairo.Context(surf)
    cr.translate(540, 1000)
    cr.scale(2.2, 2.2)                     # a close-up
    cr.translate(-540, -1000)
    film.cr = cr
    label(film, "测试", 540, 300, 1.0, 60)
    surf.flush()
    img = np.ndarray((1920, 1080, 4), np.uint8, surf.get_data())[..., 3]
    ys, xs = np.nonzero(img > 128)
    assert abs(ys.mean() - 300) < 40 and abs(xs.mean() - 540) < 40, (ys.mean(), xs.mean())


def _shot_film(tmp_path, beat, d=8.0, world="color"):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    shots = [{"id": 1, "start": 0.0, "end": 4.0, "voice_end": 3.7, "subs": []},
             {"id": 2, "start": 4.0, "end": 4.0 + d, "voice_end": 3.7 + d, "subs": []}]
    mod = types.SimpleNamespace(BEATS={2: beat}, MACHINE=None, SOLID_PROPS=True,
                                PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"])
    return Film(tmp_path, {"duration": 4.0 + d, "shots": shots}, 1080, 1920, mod, "zh", world, svg_diagrams=False)


def test_the_robot_walks_into_a_still_frame(tmp_path):
    film = _shot_film(tmp_path, dict(walk=3.5, enter=True))
    t0, t1 = 4.0 + 1 / FPS, 4.0 + 3.5
    assert film.view_trav(t0) == film.view_trav(t1), "the camera holds still while it comes in"
    assert film.robot_x(t0) < film.hip_x - 0.3 * film.W, "it starts near the left edge"
    assert abs(film.robot_x(t1) - film.hip_x) < 2, "and stops on its mark"


def test_the_robot_walks_out_of_a_still_frame(tmp_path):
    film = _shot_film(tmp_path, dict(leave=3.0))
    t0, t1 = 12.0 - 3.0 + 1 / FPS, 12.0 - 1 / FPS
    assert film.view_trav(t0) == film.view_trav(t1)
    assert film.robot_x(t1) > film.hip_x + 0.25 * film.W, "it walks off to the right"
    assert film.robot_x(5.0) == film.hip_x


def test_blurred_grass_passes_in_front(tmp_path):
    film = _shot_film(tmp_path, dict(walk=8.0))
    on = [film.foreground_cover(4.0 + k * 0.25) for k in range(32)]
    assert max(on) > 0 and min(on) == 0, "now and then something passes in front, not all the time"
    off = _shot_film(tmp_path / "b", dict(walk=8.0), world="robot")
    assert max(off.foreground_cover(4.0 + k * 0.25) for k in range(32)) == 0, "only in the colour night"


def test_leaves_drift_across_a_still_shot(tmp_path):
    still = _shot_film(tmp_path, {})
    leaves = _shot_film(tmp_path / "l", dict(drift="leaves"))
    band = slice(int(still.H * 0.2), int(still.ground))
    diff = np.abs(_frame(leaves, 7.0)[band] - _frame(still, 7.0)[band]).sum()
    assert diff > 5000


def test_shot_list_flags_still_shots_and_repeated_sizes(tmp_path):
    from robotfilm.shotlist import rows, warnings
    film = _shot_film(tmp_path, {})
    r = rows(film)
    assert [x["id"] for x in r] == [1, 2] and {"size", "camera", "moves"} <= set(r[0])
    still = {"id": 9, "size": "full", "camera": "hold", "moves": []}
    w = warnings([dict(still, id=k) for k in (1, 2, 3)])
    assert any("1–3" in x or "1-3" in x for x in w), w
    assert any("9" in x or "1" in x for x in w if "nothing moves" in x), w


def test_the_film_opens_with_the_robot_walking_in(tmp_path):
    film = _shot_film(tmp_path, {})                  # shot 1 has no walk of its own
    assert film.robot_x(0.1) < film.hip_x - 0.15 * film.W, "moving from the very first frames"
    assert abs(film.robot_x(3.2) - film.hip_x) < 2, "on its mark after about three seconds"
    assert film.view_trav(0.1) == film.view_trav(2.9), "the camera waits on the opening place"
    still = _shot_film(tmp_path / "s", {})
    still.beats[1] = {"still_open": True}
    still._plan()
    assert still.robot_x(0.1) == still.hip_x, "an episode can still open on a standing robot"


def test_shot_list_flags_a_still_opening():
    from robotfilm.shotlist import warnings
    rs = [{"id": 1, "size": "full", "camera": "push in", "moves": ["camera"]},
          {"id": 2, "size": "medium", "camera": "follow", "moves": ["walks"]}]
    assert any("opening" in x for x in warnings(rs))



def test_the_camera_never_zooms_fast_enough_to_make_you_dizzy(tmp_path):
    import math
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    shots, t = [], 0.0                      # short talk shots, a quote, then a quick walk: the hard cases
    for i, (d, q) in enumerate(((5.0, 0), (3.0, 0), (3.0, 1), (6.0, 0), (2.6, 0), (4.0, 0)), 1):
        shots.append({"id": i, "start": t, "end": t + d, "voice_end": t + d - 0.3, "subs": [], **({"quote": "q"} if q else {})})
        t += d
    mod = types.SimpleNamespace(BEATS={4: dict(walk=1.2)}, MACHINE=None,
                                PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"])
    film = Film(tmp_path, {"duration": t, "shots": shots}, 1080, 1920, mod, "zh", svg_diagrams=False)
    zs = [film.zoom(f / FPS) for f in range(int(film.tl["duration"] * FPS))]
    fastest = max(abs(math.log(b / a)) for a, b in zip(zs, zs[1:])) * FPS
    assert fastest < math.log(1.25), f"at most 25 % per second, got {math.exp(fastest) - 1:.0%}"


def test_far_things_barely_move_when_the_camera_pushes_in():
    from robotfilm.world import layer_camera
    cam = (2.0, -540.0, -900.0)                      # a close-up around (540, 900)
    sky, hills, ground = (layer_camera(cam, d) for d in (0.1, 0.5, 1.0))
    assert sky[0] < 1.15 and 1.3 < hills[0] < 1.7 and ground == cam
    assert layer_camera((1.0, 0.0, 0.0), 0.3) == (1.0, 0.0, 0.0)
    fx, fy = 540.0, 900.0                            # the point the camera pushes in on stays put in every layer
    for z, ax, ay in (sky, hills, ground):
        assert abs(ax + z * fx - fx) < 1e-6 and abs(ay + z * fy - fy) < 1e-6


def test_foreground_grass_only_comes_and_goes_at_the_frame_edges(tmp_path):
    film = _shot_film(tmp_path, dict(walk=8.0))
    W = film.W
    prev = []
    seen = 0
    for f in range(int(film.tl["duration"] * FPS) + 1):
        now = film.foreground_clumps(f / FPS)            # [(left x, width)] of the clumps in frame
        assert all(film.foreground_cover(f / FPS) in (0.0, 1.0) for _ in [0]), "never fades in or out"
        if len(now) > len(prev):                         # one came in: from the right edge
            assert now[-1][0] > W - 0.2 * W, now
        if len(now) < len(prev):                         # one went out: past the left edge
            x, w = prev[0]
            assert x + w < 0.2 * W, prev
        seen += bool(now)
        prev = now
    assert seen, "a long walk should have grass pass by"


def test_no_grass_on_short_walks(tmp_path):
    film = _shot_film(tmp_path, dict(walk=1.2))
    assert not any(film.foreground_clumps(f / FPS) for f in range(int(film.tl["duration"] * FPS)))


def test_robot_films_show_only_subtitles_and_the_title_card(tmp_path):
    import cairo
    from robotfilm.fx import label
    film = _talky_film(tmp_path)
    assert not film.sky_words and not film.show_quotes
    assert film.show_cover, "the opening title card stays"
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
    film.cr = cairo.Context(surf)
    label(film, "不要的字", 540, 300, 1.0, 60)
    surf.flush()
    assert np.ndarray((1920, 1080, 4), np.uint8, surf.get_data())[..., 3].max() == 0, "no sky words"
    on = _talky_film(tmp_path / "on")
    on.ep.SKY_WORDS = True
    assert Film(tmp_path / "on", on.tl, 1080, 1920, on.ep, "zh", svg_diagrams=False).sky_words, "an episode can still ask for them"


def _angle_film(tmp_path, angle):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    shots = [{"id": 1, "start": 0.0, "end": 5.0, "voice_end": 4.7, "subs": []},
             {"id": 2, "start": 5.0, "end": 10.0, "voice_end": 9.7, "subs": []}]
    mod = types.SimpleNamespace(BEATS={2: dict(angle=angle)} if angle else {}, MACHINE=None, SOLID_PROPS=True,
                                PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"])
    return Film(tmp_path, {"duration": 10.0, "shots": shots}, 1080, 1920, mod, "zh", "color", svg_diagrams=False)


def test_angle_drawings_are_all_there():
    from robotfilm.robot_story import ANGLES, Angles
    a = Angles(ANGLES)
    assert set(a.sprites) == {"back", "three_quarter", "low", "high", "over_shoulder"}


def test_an_angle_shot_shows_the_robot_from_that_angle(tmp_path):
    side, back = _angle_film(tmp_path, None), _angle_film(tmp_path / "b", "back")
    x0, x1 = int(side.hip_x - side.height * 0.4), int(side.hip_x + side.height * 0.4)
    y0, y1 = int(side.ground - side.height * 1.3), int(side.ground + 10)
    region = lambda f: _frame(f, 7.5)[y0:y1, x0:x1]
    assert np.abs(region(back) - region(side)).sum() > 50000
    assert _angle_film(tmp_path / "o", "over_shoulder").shot_size(1) == "full", "over the shoulder shows the place"


def test_low_and_high_angles_tilt_the_camera(tmp_path):
    low, high, flat = (_angle_film(tmp_path / n, n) for n in ("low", "high", "back"))
    assert low.tilt(7.5) > 0.05 * low.H, "looking up: the horizon drops, more sky"
    assert high.tilt(7.5) < -0.05 * high.H, "looking down: the horizon rises, more ground"
    assert flat.tilt(7.5) == 0 and low.tilt(2.0) == 0


def test_shot_list_keeps_angle_changes_rare():
    from robotfilm.shotlist import warnings
    rs = [{"id": k, "size": ("full", "medium")[k % 2], "camera": "push in", "moves": ["walks"],
           "angle": "back" if k in (2, 4, 6) else "side"} for k in range(1, 9)]
    assert any("angle" in x for x in warnings(rs)), "three angle changes are too many"
    rs[5]["angle"] = "side"
    assert not any("angle" in x for x in warnings(rs)), "two are fine"


def test_angle_changes_dissolve_instead_of_cutting(tmp_path):
    film = _angle_film(tmp_path, "low")
    ks = [film.angle_mix(f / FPS)[1] for f in range(int(film.tl["duration"] * FPS))]
    assert max(ks) == 1.0 and ks[0] == 0.0
    assert max(abs(b - a) for a, b in zip(ks, ks[1:])) < 0.1, "fades over many frames, no hard cut"
    tilts = [film.tilt(f / FPS) for f in range(int(film.tl["duration"] * FPS))]
    assert max(abs(b - a) for a, b in zip(tilts, tilts[1:])) < 0.01 * film.H, "the tilt eases in and out"


def test_svg_diagrams_are_retired_by_default(tmp_path):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    mod = types.SimpleNamespace(BEATS={}, MACHINE=None, PROPS=list("abcdefghi"))
    shots = [{"id": 1, "start": 0.0, "end": 4.0, "voice_end": 3.7}]
    film = Film(tmp_path, {"duration": 4.0, "shots": shots}, 1080, 1920, mod, "zh")
    assert film.svg_diagrams is False


def test_legacy_svg_beat_flag_is_ignored(tmp_path):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    mod = types.SimpleNamespace(BEATS={}, MACHINE=None, PROPS=list("abcdefghi"), SVG_DIAGRAMS=False)
    shots = [{"id": 1, "start": 0.0, "end": 4.0, "voice_end": 3.7}]
    film = Film(tmp_path, {"duration": 4.0, "shots": shots}, 1080, 1920, mod, "zh")
    assert film.svg_diagrams is False


def test_explicit_svg_flag_cannot_reenable_retired_renderer(tmp_path):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    shots = [{"id": 1, "start": 0.0, "end": 4.0, "voice_end": 3.7}]
    off = types.SimpleNamespace(BEATS={}, MACHINE=None, PROPS=list("abcdefghi"), SVG_DIAGRAMS=False)
    on = types.SimpleNamespace(BEATS={}, MACHINE=None, PROPS=list("abcdefghi"), SVG_DIAGRAMS=True)
    timeline = {"duration": 4.0, "shots": shots}
    assert Film(tmp_path, timeline, 1080, 1920, off, "zh", svg_diagrams=True).svg_diagrams is False
    assert Film(tmp_path, timeline, 1080, 1920, on, "zh", svg_diagrams=False).svg_diagrams is False


def test_sky_overlay_resolves_video_and_disables_legacy_auto_manim(tmp_path):
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")
    fake_mov = tmp_path / "robot2/manim/sky_zh/demo.mov"
    fake_mov.parent.mkdir(parents=True, exist_ok=True)
    fake_mov.write_bytes(b"fake-mov")
    shots = [{"id": 1, "start": 0.0, "end": 4.0, "voice_end": 3.7}]
    mod = types.SimpleNamespace(
        BEATS={},
        MACHINE=None,
        PROPS=list("abcdefghi"),
        COVER_TITLE=True,
        MANIM_AUTO=True,
        MANIM_SKY_OVERLAY={
            "zh": {"video": "robot2/manim/sky_zh/demo.mov", "x": 40, "y": 385, "width": 1000, "height": 600},
        },
    )
    tl = {"duration": 4.0, "shots": shots, "cover": {"title": "Cover Title", "subtitle": "Sub"}}
    film = Film(tmp_path, tl, 1080, 1920, mod, "zh")
    assert film.sky_overlay is not None
    assert film.sky_overlay["video"] == fake_mov
    assert film.auto_manim_diagrams == {}
    assert film._sky_overlay_rect() == (40.0, 385.0, 1000.0, 600.0, 1.0, 1.0)
    fade_start, fade_dur = film._sky_overlay_cover_window()
    assert fade_start > 0.0 and fade_dur > 0.0, "cover window keeps t=0 unobstructed before sky overlay fades in"
    # Preview half-resolution scales overlay rect proportionally
    preview = Film(tmp_path, tl, 540, 960, mod, "zh")
    assert preview._sky_overlay_rect() == (20.0, 192.5, 500.0, 300.0, 0.5, 0.5)
    # Unconfigured language without storyboard stays None
    en_film = Film(tmp_path, tl, 1080, 1920, mod, "en")
    assert en_film.sky_overlay is None


def test_bespoke_sky_cache_changes_when_its_timeline_changes(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from robotfilm import manim_selector

    calls = []

    def fake_manim(command, **kwargs):
        media = Path(command[command.index("--media_dir") + 1])
        media.mkdir(parents=True, exist_ok=True)
        (media / "SkyExplainFull.mov").write_bytes(f"video {len(calls)}".encode())
        calls.append(command)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(manim_selector, "_manim_bin", lambda: "manim")
    monkeypatch.setattr(manim_selector.subprocess, "run", fake_manim)
    script = tmp_path / "sky.py"
    timeline = tmp_path / "timeline.json"
    script.write_text("# reads timeline.json\n")
    timeline.write_text('{"duration":30}')
    args = (script, "SkyExplainFull", tmp_path / "cache", 30)
    first = manim_selector._render_sky_script(*args, timeline_path=timeline)
    assert manim_selector._render_sky_script(*args, timeline_path=timeline) == first
    timeline.write_text('{"duration":28}')
    assert manim_selector._render_sky_script(*args, timeline_path=timeline) != first
    assert len(calls) == 2


def test_layout_review_flags_moon_overlap_for_a_tilted_shot(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from robotfilm import robot_story

    monkeypatch.setattr(robot_story, "prepare_sky_overlay", lambda *a, **kw: {
        "video": tmp_path / "unused.mov", "x": 40, "y": 385, "width": 1000, "height": 600,
    })
    rows = [{"id": 1, "start": 0.0, "end": 3.0, "voice_end": 2.7, "narration": "练习写代码。"},
            {"id": 2, "start": 3.0, "end": 6.0, "voice_end": 5.5, "narration": "镜头降低。"}]
    timeline = {"duration": 6.0, "shots": rows, "cover": {"title": "检查图解"}}
    beats = SimpleNamespace(PROPS=[], MACHINE=None, BEATS={1: {"walk": 1.0}, 2: {"angle": "low"}})
    film = robot_story.Film(tmp_path, timeline, 1080, 1920, beats, "zh")
    assert film.background_modes[1] == "default"
    samples = robot_story.layout_samples(film)
    assert any(label == "cover fade" for label, _ in samples)
    assert any(label.startswith("2 / ") for label, _ in samples)
    warnings = robot_story.sky_layout_warnings(film, samples)
    assert len(warnings) == 1 and warnings[0].startswith("2 / ")


def test_emotional_sky_mood_lighting_tints_world_and_crossfades_smoothly(tmp_path):
    import cairo
    from types import SimpleNamespace
    from robotfilm.world import World
    from robotfilm import robot_story

    def render_sky_rgb(tint):
        w = World(360, 640, palette="color")
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 360, 640)
        w.draw(cairo.Context(surf), 0.0, 2.0, mood_tint=tint)
        surf.flush()
        arr = np.ndarray((640, 360, 4), np.uint8, surf.get_data())
        # Cairo ARGB32 on little-endian macOS is BGRA in memory: channel 2 = Red, channel 0 = Blue
        sky_band = arr[80:220, 40:320]
        return float(sky_band[..., 2].mean()), float(sky_band[..., 0].mean())

    base_r, _ = render_sky_rgb(None)
    tens_r, _ = render_sky_rgb(robot_story.Film.MOOD_TINTS["tension"])
    assert tens_r > base_r + 12.0, f"tension mood tint must noticeably warm the red sky channel ({base_r} -> {tens_r})"

    rows = [
        {"id": 1, "start": 0.0, "end": 4.0, "voice_end": 3.8, "narration": "平静地观察世界。"},
        {"id": 2, "start": 4.0, "end": 8.0, "voice_end": 7.8, "narration": "政治对抗推高了短期国债收益率和市场风险。"},
        {"id": 3, "start": 8.0, "end": 12.0, "voice_end": 11.8, "narration": "两派温和力量合作推动改革。"},
    ]
    tl = {"duration": 12.0, "shots": rows}
    beats = SimpleNamespace(PROPS=[], MACHINE=None, BEATS={1: {}, 2: {}, 3: {}})
    film = robot_story.Film(tmp_path, tl, 1080, 1920, beats, "zh")
    assert film.shot_moods == ["calm", "tension", "warm"]
    # Calm midpoint has no tint; tension midpoint has full tension alpha; boundary smoothly crossfades
    assert film._mood_tint_at(2.0) is None
    mid_tens = film._mood_tint_at(6.0)
    edge_tens = film._mood_tint_at(4.0)
    assert mid_tens is not None and edge_tens is not None
    assert 0.05 < edge_tens[3] < mid_tens[3]

    # Explicit beat mood and MOOD_LIGHTING=False both work cleanly
    beats_off = SimpleNamespace(PROPS=[], MACHINE=None, MOOD_LIGHTING=False, BEATS={1: {"mood": "tension"}, 2: {}, 3: {}})
    film_off = robot_story.Film(tmp_path / "off", tl, 1080, 1920, beats_off, "zh")
    assert film_off.shot_moods[0] == "tension"
    assert film_off._mood_tint_at(2.0) is None


def test_cover_subtitle_wraps_within_safe_margins_and_never_clips(tmp_path):
    import cairo
    from types import SimpleNamespace
    from robotfilm import robot_story

    tl = {
        "duration": 6.0,
        "cover": {
            "title": "What's an AI Harness?",
            "subtitle": "Models bring intelligence. Harnesses turn it into action.",
        },
        "shots": [{"id": 1, "start": 0.0, "end": 6.0, "voice_end": 5.5, "narration": "Hello."}],
    }
    beats = SimpleNamespace(PROPS=[], MACHINE=None, BEATS={1: {}})
    film = robot_story.Film(tmp_path, tl, 1080, 1920, beats, "en")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
    cr = cairo.Context(surf)
    film._cover(cr, 0.2)
    surf.flush()
    img = np.ndarray((1920, 1080, 4), np.uint8, surf.get_data())
    # Subtitle sits around y in [650..900]; check pure white subtitle text pixels (R,G,B > 210)
    sub_band = img[650:900, :, :]
    white_mask = (sub_band[..., 0] > 210) & (sub_band[..., 1] > 210) & (sub_band[..., 2] > 210)
    assert white_mask.sum() > 200, "cover subtitle should render visibly"
    # Left 30px and right 30px edges MUST be completely clear of clipped subtitle glyphs
    assert white_mask[:, :30].sum() == 0, "cover subtitle clipped on left edge!"
    assert white_mask[:, -30:].sum() == 0, "cover subtitle clipped on right edge!"


def test_polish_suite_lamp_clearance_cjk_word_wrap_and_closing_fade(tmp_path):
    import cairo
    from types import SimpleNamespace
    from robotfilm.world import World
    from robotfilm.compose import smart_fit_rows
    from robotfilm import robot_story

    # 1. Portrait roadside streetlamp scale clears the Manim sky stage bottom (y=985)
    w = World(1080, 1920, palette="color")
    lamp_top_y = w.horizon - 235 * w.roadside_s
    lamp_arm_peak_y = lamp_top_y - 14 * w.roadside_s
    assert lamp_arm_peak_y > 985.0, f"streetlamp arm ({lamp_arm_peak_y:.1f}) must sit below Manim stage bottom (985)"

    # 2. Chinese subtitle smart wrapping preserves 2-char words like '转化' instead of splitting '转 / 化'
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
    cr = cairo.Context(surf)
    rows, _ = smart_fit_rows(cr, "才能将一段文案转化为一条完整的视频", 52.0, 480.0, keep=["完整的视频"])
    assert len(rows) == 2
    assert not (rows[0].endswith("转") and rows[1].startswith("化")), f"split Chinese word '转化': {rows}"

    # 3. Closing 0.65s cinema fade-out darkens the final frames cleanly (and respects CLOSING_FADE=False)
    tl = {
        "duration": 6.0,
        "shots": [{"id": 1, "start": 0.0, "end": 6.0, "voice_end": 5.2, "narration": "结尾测试。", "subs": []}],
    }
    film = robot_story.Film(tmp_path, tl, 1080, 1920, SimpleNamespace(PROPS=[], MACHINE=None, BEATS={1: {}}), "zh")
    mid_luma = float(_frame(film, 3.0).mean())
    end_luma = float(_frame(film, 5.95).mean())
    assert end_luma < mid_luma * 0.68, f"closing fade should dim final frame ({mid_luma:.1f} -> {end_luma:.1f})"

    film_off = robot_story.Film(
        tmp_path / "off", tl, 1080, 1920,
        SimpleNamespace(PROPS=[], MACHINE=None, CLOSING_FADE=False, BEATS={1: {}}), "zh",
    )
    assert float(_frame(film_off, 5.95).mean()) > mid_luma * 0.85


def test_qa_frames_and_visual_preflight_gates(tmp_path):
    import json
    import cairo
    from types import SimpleNamespace
    from robotfilm import robot_story

    tl = {
        "duration": 12.0,
        "cover": {"title": "What Is AI Harness?", "subtitle": "From Prompt Tricks to Reliable Engineering"},
        "shots": [
            {
                "id": 1, "start": 0.0, "end": 6.0, "voice_end": 5.5,
                "narration": "First shot.",
                "subs": [{"text": "First clean subtitle line", "start": 2.4, "end": 5.2}],
            },
            {
                "id": 2, "start": 6.0, "end": 12.0, "voice_end": 11.2,
                "narration": "Second shot.",
                "subs": [{"text": "Second clean subtitle line", "start": 6.4, "end": 10.8}],
            },
        ],
    }
    beats = SimpleNamespace(PROPS=[], MACHINE=None, MANIM_AUTO=False, BEATS={1: {}, 2: {}})
    film = robot_story.Film(tmp_path, tl, 1080, 1920, beats, "en", world="color")

    report = robot_story.render_qa_frames(film, tmp_path, "en", max_samples=6)
    assert report["ok"] is True
    assert report["errors"] == []
    assert len(report["frames"]) >= 4
    assert Path(report["grid"]).is_file()
    assert Path(report["report_path"]).is_file()
    assert all(Path(item["path"]).is_file() for item in report["frames"])

    # Gate catches degraded Manim fallback via sky_recovery_en.json
    rec_path = tmp_path / "robot2/review/sky_recovery_en.json"
    rec_path.write_text(json.dumps({"degraded": True, "selected_tool": "manim_auto_sky"}), encoding="utf-8")
    samples = robot_story.qa_preflight_samples(film, max_samples=6)
    degraded_rep = robot_story.run_visual_preflight_gates(film, samples, tmp_path, "en")
    assert degraded_rep["ok"] is False
    assert any(err["code"] == "SKY_DEGRADED" for err in degraded_rep["errors"])

    # Gate catches clipped bright cover text touching the left edge
    rec_path.unlink()
    bad_cover = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
    cr = cairo.Context(bad_cover)
    cr.set_source_rgb(1.0, 0.96, 0.85)
    cr.rectangle(0, 500, 30, 80)  # 80 bright rows touching x=0 inside cover band
    cr.fill()
    clip_rep = robot_story.run_visual_preflight_gates(
        film, samples, tmp_path, "en", surfaces={samples[0][0]: bad_cover},
    )
    assert clip_rep["ok"] is False
    assert any(err["code"] == "COVER_CLIP" for err in clip_rep["errors"])


def test_world_phase_b_smooth_ridges_and_valley_mist():
    import cairo
    from robotfilm.world import World

    w = World(1080, 1920, palette="color")
    # Smoothstep ridge interpolation has continuous zero slope at every control vertex
    span = w.W * 3
    n = len(w.far["h"])
    step = span / n
    y_left = w._ridge_y(w.far, step - 1.0)
    y_mid = w._ridge_y(w.far, step)
    y_right = w._ridge_y(w.far, step + 1.0)
    # Second difference at vertex is tiny compared to sharp linear corner
    assert abs((y_right - y_mid) - (y_mid - y_left)) < 0.25

    # Valley mist responds subtly to emotional mood_tint and renders cleanly with 3-tier pines
    def _render_world(mood_tint):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
        w.draw(cairo.Context(surf), 120.0, 2.5, mood_tint=mood_tint)
        arr = np.frombuffer(surf.get_data(), dtype=np.uint8).reshape((1920, 1080, 4))
        return arr[:, :, [2, 1, 0]].astype(np.float32)

    calm = _render_world(None)
    warm = _render_world((0.92, 0.56, 0.24, 0.18))
    cool = _render_world((0.15, 0.45, 0.95, 0.18))
    # Valley mist band right behind near hills (y in [960..1120]) picks up warm tint subtly
    assert float(warm[960:1120, :, 0].mean()) > float(calm[960:1120, :, 0].mean()) + 2.0
    # Wet road reflection band just below horizon (y in [1310..1400]) shifts warmth (R - B) with mood_tint
    warm_road_warmth = float((warm[1310:1400, :, 0] - warm[1310:1400, :, 2]).mean())
    cool_road_warmth = float((cool[1310:1400, :, 0] - cool[1310:1400, :, 2]).mean())
    assert warm_road_warmth > cool_road_warmth + 3.0


def test_v3_cinema_suite_robot_soul_breathing_camera_hero_cover_and_manim_motifs(tmp_path):
    from types import SimpleNamespace
    from robotfilm import robot_story, manim_kit

    tl = {
        "duration": 20.0,
        "cover": {
            "kicker": "AI 认知 · 深度思考",
            "title": "不要让过去的教育",
            "subtitle": "成为未来探索世界的边界",
        },
        "shots": [
            {"id": 1, "start": 0.0, "end": 10.0, "voice_end": 9.2, "narration": "思考。", "subs": []},
            {"id": 2, "start": 10.0, "end": 20.0, "voice_end": 19.0, "narration": "温暖。", "subs": []},
        ],
    }
    beats = SimpleNamespace(
        PROPS=[], MACHINE=None, MANIM_AUTO=False, STEADY_CAMERA=True,
        BEATS={
            1: {"walk": 0.0, "mood": "clarity", "actions": [{"pose": "think", "duration": 10.0}]},
            2: {"walk": 0.0, "mood": "warm", "actions": [{"pose": "heart", "duration": 10.0}]},
        },
    )
    film = robot_story.Film(tmp_path, tl, 1080, 1920, beats, "zh", world="color")

    # 1. Breathing cinema camera glides smoothly upward under STEADY_CAMERA=True (and respects opt-out)
    z0, z_mid, z_late = film.zoom(0.0), film.zoom(8.0), film.zoom(18.0)
    assert z_late > z0 + 0.015
    assert z_late < 1.12
    beats_flat = SimpleNamespace(PROPS=[], MACHINE=None, MANIM_AUTO=False, STEADY_CAMERA=True, BREATHING_CAMERA=False, BEATS={1: {}, 2: {}})
    film_flat = robot_story.Film(tmp_path / "flat", tl, 1080, 1920, beats_flat, "zh", world="color")
    assert abs(film_flat.zoom(18.0) - film_flat.zoom(12.0)) < 1e-4
    assert film.zoom(18.0) > film_flat.zoom(18.0) + 0.015

    # 2. Robot expressions map cleanly from active pose & mood
    assert film._robot_expression(0, 4.0) == "think"
    assert film._robot_expression(1, 14.0) == "warm"

    # 3. Hero cover with kicker pill + gold divider passes automated edge-clipping gate
    rep = robot_story.render_qa_frames(film, tmp_path, "zh", max_samples=4)
    assert rep["ok"] is True and rep["errors"] == []

    # 4. New Manim hero motifs are registered in MOTIFS and exported
    for name in ("spotlight_quote", "breaking_ceiling", "flywheel_loop"):
        assert name in manim_kit.MOTIFS
        assert callable(getattr(manim_kit, f"build_{name}"))
    assert callable(manim_kit.soft_bloom)


def test_level1_elastic_motion_library_jump_and_non_sliding_dance(tmp_path):
    from types import SimpleNamespace
    from robotfilm import robot_story
    from robotfilm.poses import POSES, resolve
    from robotfilm.walker import STAND, blend_elastic

    # 1. All new Level 1 dynamic poses are registered and return valid joint dicts
    for name in ("dance", "dance_groove", "celebrate", "jump", "explain", "clap", "run", "nod", "shake_head", "moonwalk", "crouch", "stretch", "salute"):
        fn = resolve(name)
        assert callable(fn)
        q = fn(0.5, 2.0)
        assert isinstance(q, dict) and "lean" in q and "ua_f" in q

    # 2. Classic poses now breathe/move organically over time (wave actually waves!)
    w0 = POSES["wave"](0.0, 2.0)
    w1 = POSES["wave"](0.22, 2.0)
    assert abs(w1["la_f"] - w0["la_f"]) > 10.0

    # 3. Celebrate/jump reaches real airborne height and returns cleanly to ground
    peak_jump = max(POSES["celebrate"](k * 0.05, 1.5).get("jump", 0.0) for k in range(28))
    assert peak_jump > 0.18
    assert POSES["celebrate"](0.10, 1.5).get("jump", 0.0) == 0.0

    # 4. Disney elastic blend overshoots slightly before settling at exact target
    target = {**STAND, "ua_f": 120.0, "la_f": 150.0, "head": -20.0}
    mid_q = blend_elastic(STAND, target, 0.72, overshoot=0.16)
    end_q = blend_elastic(STAND, target, 1.0, overshoot=0.16)
    assert mid_q["ua_f"] > STAND["ua_f"] + (target["ua_f"] - STAND["ua_f"]) * 0.85
    assert abs(end_q["ua_f"] - target["ua_f"]) < 1e-6

    # 5. Dancing/jumping in place does NOT falsely scroll the background road travel
    tl = {
        "duration": 4.0,
        "shots": [{"id": 1, "start": 0.0, "end": 4.0, "voice_end": 3.5, "narration": "跳舞。", "subs": []}],
    }
    beats = SimpleNamespace(
        PROPS=[], MACHINE=None, MANIM_AUTO=False,
        BEATS={1: {"walk": 0.0, "still_open": True, "actions": [{"pose": "dance", "duration": 2.0}, {"pose": "celebrate", "duration": 2.0}]}},
    )
    film = robot_story.Film(tmp_path, tl, 1080, 1920, beats, "zh", world="color")
    assert film.trav(3.9) == 0.0
    # Smooth frame rendering succeeds across crouch, airborne jump, and dance
    assert _frame(film, 1.0).shape == (1920, 1080)
    assert _frame(film, 2.6).shape == (1920, 1080)
