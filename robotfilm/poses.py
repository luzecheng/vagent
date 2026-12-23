"""Living procedural robot motion library (Level 1 — Pixar/Disney elastic kinematics).

Every named pose is a deterministic callable ``(lt, duration) -> pose_dict`` (with optional
``jump`` fraction of body height) so the robot breathes, shifts weight, gestures naturally,
waves, explains, claps, runs, dances, and jumps with anticipation & cushioned landing.

Backward compatible: ``resolve(name)`` still returns ``POSES[name]`` and accepts raw dicts
or custom episode callables.
"""
from __future__ import annotations

import math

from vagent.motions import LABELS as PULSE_MOVES, side_pose

from .mocap import BUNDLED_CLIPS, load_mocap_pose
from .walker import STAND, with_idle_life


def P(**kw):
    return {**STAND, **kw}


def _s(k: float) -> float:
    k = max(0.0, min(1.0, float(k)))
    return k * k * (3.0 - 2.0 * k)


# ---------------------------------------------------------------------------
# Upgraded living classic poses (all preserve original silhouette + add life)
# ---------------------------------------------------------------------------

def stand(lt: float, _duration: float = 1.0):
    return with_idle_life(STAND, lt, weight=1.0)


def think(lt: float, _duration: float = 1.0):
    tap = math.sin(lt * 2.4)
    q = P(
        lean=3.5 + 0.8 * math.sin(lt * 1.4),
        head=10.0 + 3.2 * math.sin(lt * 1.15),
        ua_f=28.0 + 2.5 * tap,
        la_f=156.0 + 5.5 * tap,
        ua_b=-6.0,
        la_b=24.0 + 3.0 * math.sin(lt * 1.4),
        th_f=6.0, sh_f=-8.0, th_b=-3.0, sh_b=-2.0,
    )
    return with_idle_life(q, lt, weight=0.65)


def look_up(lt: float, _duration: float = 1.0):
    awe = math.sin(lt * 1.5)
    q = P(
        lean=-3.0 - 1.0 * awe,
        head=-30.0 - 3.5 * awe,
        ua_f=8.0 + 4.0 * awe,
        la_f=26.0 + 6.0 * awe,
        ua_b=-6.0,
        la_b=14.0,
        th_f=5.0, sh_f=-6.0, th_b=-4.0, sh_b=-3.0,
    )
    return with_idle_life(q, lt, weight=0.7)


def point(lt: float, _duration: float = 1.0):
    pulse = math.sin(lt * 3.8) * math.exp(-0.25 * lt) + 0.35 * math.sin(lt * 2.1)
    q = P(
        lean=4.5 + 1.0 * pulse,
        head=-14.0 - 2.2 * pulse,
        ua_f=126.0 + 6.5 * pulse,
        la_f=136.0 + 8.0 * pulse,
        ua_b=-10.0,
        la_b=18.0,
        th_f=8.0, sh_f=-10.0, th_b=-5.0, sh_b=-4.0,
    )
    return with_idle_life(q, lt, weight=0.6)


def shrug(lt: float, _duration: float = 1.0):
    k = math.sin(min(1.0, lt / 0.85) * math.pi) * 0.45 + 0.55 + 0.12 * math.sin(lt * 2.6)
    q = P(
        lean=-2.5 * k,
        head=6.0 + 5.0 * math.sin(lt * 2.2),
        ua_f=22.0 + 14.0 * k,
        la_f=92.0 + 18.0 * k,
        ua_b=-20.0 - 10.0 * k,
        la_b=78.0 + 16.0 * k,
        th_f=8.0, sh_f=-12.0, th_b=-2.0, sh_b=-6.0,
    )
    return with_idle_life(q, lt, weight=0.55)


def read(lt: float, _duration: float = 1.0):
    scan = math.sin(lt * 2.8)
    q = P(
        lean=5.0,
        head=22.0 + 3.0 * scan,
        ua_f=36.0 + 2.0 * math.sin(lt * 1.6),
        la_f=96.0 + 3.5 * scan,
        ua_b=30.0,
        la_b=92.0 - 2.5 * scan,
        th_f=5.0, sh_f=-7.0,
    )
    return with_idle_life(q, lt, weight=0.6)


def bow(lt: float, duration: float = 1.6):
    # Smooth dip into respectful bow then gently rise back
    phase = min(1.0, lt / max(0.8, min(2.2, duration)))
    dip = math.sin(phase * math.pi) ** 0.85
    q = P(
        lean=2.0 + 22.0 * dip,
        head=4.0 + 26.0 * dip,
        ua_f=6.0 + 16.0 * dip,
        la_f=14.0 + 22.0 * dip,
        ua_b=-2.0 + 12.0 * dip,
        la_b=6.0 + 18.0 * dip,
        th_f=4.0 + 12.0 * dip,
        sh_f=-4.0 - 14.0 * dip,
        th_b=-2.0 + 10.0 * dip,
        sh_b=-2.0 - 12.0 * dip,
    )
    return q


def hold(lt: float, _duration: float = 1.0):
    sway = math.sin(lt * 1.9)
    q = P(
        lean=2.5,
        head=4.0 + 2.0 * sway,
        ua_f=34.0 + 3.0 * sway,
        la_f=82.0 + 4.0 * sway,
        ua_b=26.0 + 2.0 * sway,
        la_b=78.0 + 3.0 * sway,
        th_f=5.0, sh_f=-6.0,
    )
    return with_idle_life(q, lt, weight=0.6)


def wave(lt: float, _duration: float = 1.0):
    # True friendly overhead wave with rhythmic forearm oscillation & happy knee bounce!
    osc = math.sin(lt * 7.2)
    bounce = 0.5 - 0.5 * math.cos(lt * 7.2)
    q = P(
        lean=-2.0 + 2.5 * osc,
        head=-10.0 + 4.5 * osc,
        ua_f=150.0 + 8.0 * osc,
        la_f=168.0 + 24.0 * math.sin(lt * 7.2 - 0.45),
        ua_b=-12.0 - 4.0 * osc,
        la_b=18.0,
        th_f=5.0 + 6.0 * bounce,
        sh_f=-7.0 - 10.0 * bounce,
        th_b=-3.0 + 4.0 * bounce,
        sh_b=-4.0 - 8.0 * bounce,
    )
    return q


def reflect(lt: float, _duration: float = 1.0):
    nod = math.sin(lt * 1.45)
    q = P(
        lean=2.5 + 1.2 * nod,
        head=16.0 + 4.5 * nod,
        ua_f=22.0 + 3.0 * nod,
        la_f=112.0 + 5.0 * nod,
        ua_b=15.0,
        la_b=72.0 + 3.0 * nod,
        th_f=5.0, sh_f=-7.0,
    )
    return with_idle_life(q, lt, weight=0.6)


def heart(lt: float, _duration: float = 1.0):
    beat = (0.5 + 0.5 * math.sin(lt * 2.5)) ** 1.6
    q = P(
        lean=-1.5 - 1.2 * beat,
        head=-5.0 - 3.0 * beat,
        ua_f=18.0 + 3.5 * beat,
        la_f=138.0 + 5.5 * beat,
        ua_b=-6.0,
        la_b=24.0 + 4.0 * beat,
        th_f=5.0, sh_f=-6.0,
    )
    return with_idle_life(q, lt, weight=0.65)


def breathe(lt: float, _duration: float = 1.0):
    inhale = 0.5 - 0.5 * math.cos(lt * 1.65)  # smooth 3.8s deep breath cycle
    q = P(
        lean=-3.5 * inhale + 1.0,
        head=-22.0 * inhale - 4.0,
        ua_f=-18.0 + 28.0 * inhale,
        la_f=34.0 + 36.0 * inhale,
        ua_b=-20.0 + 24.0 * inhale,
        la_b=28.0 + 32.0 * inhale,
        th_f=4.0 + 6.0 * (1.0 - inhale),
        sh_f=-6.0 - 10.0 * (1.0 - inhale),
        th_b=-2.0 + 4.0 * (1.0 - inhale),
        sh_b=-4.0 - 8.0 * (1.0 - inhale),
    )
    return q


def reach(lt: float, _duration: float = 1.0):
    ext = 0.5 + 0.5 * math.sin(lt * 2.0 - 0.8)
    q = P(
        lean=6.0 + 3.0 * ext,
        head=-12.0 - 3.0 * ext,
        ua_f=106.0 + 16.0 * ext,
        la_f=144.0 + 16.0 * ext,
        ua_b=-16.0 - 6.0 * ext,
        la_b=8.0,
        th_f=14.0 + 4.0 * ext,
        sh_f=-12.0 - 4.0 * ext,
        th_b=-10.0 - 3.0 * ext,
        sh_b=-8.0,
        ft_b=10.0 * ext,
    )
    return with_idle_life(q, lt, weight=0.45)


def cross_arms(lt: float, _duration: float = 1.0):
    sway = math.sin(lt * 1.4)
    q = P(
        lean=-1.0 + 1.5 * sway,
        head=4.0 + 3.0 * math.sin(lt * 1.9),
        ua_f=20.0 + 2.0 * sway,
        la_f=102.0 + 3.0 * sway,
        ua_b=16.0 - 2.0 * sway,
        la_b=96.0 - 3.0 * sway,
        th_f=6.0 + 2.0 * sway,
        sh_f=-8.0,
        th_b=-5.0,
        sh_b=-4.0,
    )
    return with_idle_life(q, lt, weight=0.55)


def work(lt: float, _duration: float = 1.0):
    return P(
        lean=8.0 + 1.5 * math.sin(lt * 4.5),
        head=18.0 + 2.5 * math.sin(lt * 4.5),
        ua_f=46.0 + 5.0 * math.sin(lt * 9.0),
        la_f=88.0 + 16.0 * math.sin(lt * 9.0),
        ua_b=40.0 + 4.0 * math.sin(lt * 9.0 + 2.0),
        la_b=80.0 + 14.0 * math.sin(lt * 9.0 + 2.0),
        th_f=10.0, sh_f=-12.0, th_b=-4.0, sh_b=-6.0,
    )


# ---------------------------------------------------------------------------
# Brand-new Level 1 Dynamic Human & Dance Motion Clips
# ---------------------------------------------------------------------------

def dance_groove(lt: float, _duration: float = 1.0):
    """Energetic 116-BPM street-groove dance: deep bouncy knees, high-low swinging arms, head nod, toe pops."""
    w = 116.0 / 60.0 * math.tau  # ~12.15 rad/s beat frequency
    beat = 0.5 - 0.5 * math.cos(w * lt)          # double-time knee pump
    groove = math.sin(w * 0.5 * lt)              # alternating L/R groove swing
    groove_lag = math.sin(w * 0.5 * lt - 0.45)   # forearm follow-through
    hop = max(0.0, math.sin(w * lt - 0.85)) ** 3 * 0.055
    return P(
        lean=6.0 + 10.0 * beat + 7.5 * groove,
        head=-14.0 + 18.0 * beat + 7.0 * groove_lag,
        ua_f=42.0 + 78.0 * groove + 18.0 * beat,
        la_f=92.0 + 76.0 * groove_lag + 20.0 * beat,
        ua_b=38.0 - 74.0 * groove + 16.0 * beat,
        la_b=86.0 - 70.0 * groove_lag + 18.0 * beat,
        th_f=14.0 + 24.0 * beat + 16.0 * max(0.0, groove),
        sh_f=-18.0 - 36.0 * beat - 18.0 * max(0.0, groove),
        th_b=10.0 + 22.0 * beat + 16.0 * max(0.0, -groove),
        sh_b=-14.0 - 34.0 * beat - 18.0 * max(0.0, -groove),
        ft_f=24.0 * max(0.0, groove),
        ft_b=24.0 * max(0.0, -groove),
        jump=hop,
    )


def celebrate(lt: float, _duration: float = 1.0):
    """Disney anticipation crouch -> explosive victory jump -> cushioned landing -> rebound (1.35s loop)."""
    period = 1.35
    u = (lt % period) / period
    if u < 0.24:
        # Deep anticipation crouch, arms pulled back
        k = _s(u / 0.24)
        return P(
            lean=2.0 + 16.0 * k,
            head=10.0 * k,
            ua_f=2.0 - 38.0 * k,
            la_f=6.0 - 24.0 * k,
            ua_b=-2.0 - 34.0 * k,
            la_b=2.0 - 20.0 * k,
            th_f=2.0 + 34.0 * k,
            sh_f=-38.0 * k,
            th_b=-2.0 + 30.0 * k,
            sh_b=-2.0 - 34.0 * k,
            jump=0.0,
        )
    if u < 0.66:
        # Airborne leap: high parabolic jump, arms skyward V-celebration, tucked joyful knees
        air = (u - 0.24) / 0.42
        arc = math.sin(air * math.pi)
        arms = _s(min(1.0, air * 1.9))
        return P(
            lean=-4.0 * arc,
            head=-22.0 * arc,
            ua_f=-36.0 + 196.0 * arms,
            la_f=-18.0 + 190.0 * arms,
            ua_b=-36.0 + 174.0 * arms,
            la_b=-18.0 + 178.0 * arms,
            th_f=36.0 * (1.0 - 0.35 * arc),
            sh_f=-38.0 - 24.0 * arc,
            th_b=-18.0 * arc + 28.0 * (1.0 - arc),
            sh_b=-36.0 - 28.0 * arc,
            ft_f=26.0 * arc,
            ft_b=28.0 * arc,
            jump=0.24 * arc,
        )
    if u < 0.84:
        # Cushioned impact compression on landing
        land = math.sin(((u - 0.66) / 0.18) * math.pi)
        return P(
            lean=4.0 + 11.0 * land,
            head=6.0 * land - 6.0 * (1.0 - land),
            ua_f=140.0 - 70.0 * ((u - 0.66) / 0.18),
            la_f=156.0 - 65.0 * ((u - 0.66) / 0.18),
            ua_b=118.0 - 70.0 * ((u - 0.66) / 0.18),
            la_b=138.0 - 65.0 * ((u - 0.66) / 0.18),
            th_f=4.0 + 26.0 * land,
            sh_f=-6.0 - 32.0 * land,
            th_b=2.0 + 22.0 * land,
            sh_b=-4.0 - 28.0 * land,
            jump=0.0,
        )
    # Elastic settle back to ready
    rec = _s((u - 0.84) / 0.16)
    return P(
        lean=4.0 * (1.0 - rec) + 2.0 * rec,
        head=-6.0 * (1.0 - rec),
        ua_f=70.0 * (1.0 - rec) + 12.0 * rec,
        la_f=91.0 * (1.0 - rec) + 22.0 * rec,
        ua_b=48.0 * (1.0 - rec) - 2.0 * rec,
        la_b=73.0 * (1.0 - rec) + 8.0 * rec,
        th_f=4.0, sh_f=-4.0, th_b=-2.0, sh_b=-2.0,
        jump=0.0,
    )


def explain(lt: float, _duration: float = 1.0):
    """TED-talk / creator rhetorical speaking gestures synced to natural conversational rhythm."""
    cad = math.sin(lt * 3.2)
    emph = math.sin(lt * 1.6 + 0.6)
    lag = math.sin(lt * 3.2 - 0.5)
    q = P(
        lean=5.5 + 2.5 * emph,
        head=-5.0 + 6.5 * cad + 3.0 * emph,
        ua_f=34.0 + 24.0 * max(0.0, cad) + 14.0 * emph,
        la_f=86.0 + 30.0 * max(0.0, lag) + 18.0 * emph,
        ua_b=24.0 + 22.0 * max(0.0, -cad) - 8.0 * emph,
        la_b=78.0 + 26.0 * max(0.0, -lag) + 10.0 * emph,
        th_f=7.0 + 3.0 * emph,
        sh_f=-9.0 - 4.0 * emph,
        th_b=-4.0,
        sh_b=-5.0,
    )
    return with_idle_life(q, lt, weight=0.4)


def clap(lt: float, _duration: float = 1.0):
    """Cheerful rhythmic applause with bouncy knees and head bob."""
    w = 3.8 * math.tau
    hit = 0.5 - 0.5 * math.cos(w * lt)  # 1 at clap contact, 0 when hands open
    bounce = 0.5 - 0.5 * math.cos(w * 0.5 * lt)
    return P(
        lean=4.0 + 3.0 * bounce,
        head=-6.0 + 7.0 * bounce,
        ua_f=44.0 + 10.0 * hit,
        la_f=104.0 + 22.0 * hit,
        ua_b=38.0 + 10.0 * hit,
        la_b=98.0 + 20.0 * hit,
        th_f=6.0 + 10.0 * bounce,
        sh_f=-8.0 - 15.0 * bounce,
        th_b=2.0 + 8.0 * bounce,
        sh_b=-4.0 - 12.0 * bounce,
    )


def run(lt: float, _duration: float = 1.0):
    """Energetic athletic running stride with airborne push-off."""
    w = (1.0 / 0.62) * math.tau
    s1 = math.sin(w * lt)
    c1 = math.cos(w * lt)
    flight = max(0.0, abs(c1) - 0.55) / 0.45 * 0.048
    return P(
        lean=16.0 + 3.0 * abs(s1),
        head=-8.0 + 3.0 * c1,
        ua_f=-42.0 * s1 + 8.0,
        la_f=-42.0 * s1 + 78.0 + 12.0 * max(0.0, -s1),
        ua_b=42.0 * s1 + 8.0,
        la_b=42.0 * s1 + 78.0 + 12.0 * max(0.0, s1),
        th_f=38.0 * s1 + 6.0,
        sh_f=38.0 * s1 - 46.0 * max(0.0, -c1) - 18.0,
        th_b=-38.0 * s1 + 6.0,
        sh_b=-38.0 * s1 - 46.0 * max(0.0, c1) - 18.0,
        ft_f=22.0 * max(0.0, -s1),
        ft_b=22.0 * max(0.0, s1),
        jump=flight,
    )


def nod(lt: float, _duration: float = 1.0):
    """Clear affirmative nodding with warm relaxed posture."""
    n = math.sin(lt * 6.4)
    q = P(
        lean=3.0 + 1.5 * n,
        head=6.0 + 14.0 * n,
        ua_f=14.0, la_f=44.0 + 6.0 * n,
        ua_b=4.0, la_b=24.0,
        th_f=5.0, sh_f=-7.0,
    )
    return with_idle_life(q, lt, weight=0.4)


def shake_head(lt: float, _duration: float = 1.0):
    """Expressive skeptical recoil with subtle hand-stop gesture."""
    shk = math.sin(lt * 7.5)
    q = P(
        lean=-4.0 + 2.0 * shk,
        head=-4.0 + 7.0 * shk,
        ua_f=48.0 + 6.0 * shk,
        la_f=126.0 + 12.0 * shk,
        ua_b=-10.0,
        la_b=18.0,
        th_f=6.0, sh_f=-8.0,
    )
    return with_idle_life(q, lt, weight=0.4)


def moonwalk(lt: float, _duration: float = 1.0):
    """Smooth gliding moonwalk with alternating toe-pop knee bends and jazz arm styling."""
    w = 1.15 * math.tau
    sw = math.sin(w * lt)
    pop_f = max(0.0, sw)
    pop_b = max(0.0, -sw)
    return P(
        lean=10.0 + 3.0 * math.cos(w * lt),
        head=-12.0 + 5.0 * math.cos(w * lt),
        ua_f=18.0 + 28.0 * pop_b - 18.0 * pop_f,
        la_f=62.0 + 32.0 * pop_b,
        ua_b=14.0 + 28.0 * pop_f - 18.0 * pop_b,
        la_b=56.0 + 32.0 * pop_f,
        th_f=26.0 * pop_f - 16.0 * pop_b,
        sh_f=-34.0 * pop_f - 6.0 * pop_b,
        th_b=26.0 * pop_b - 16.0 * pop_f,
        sh_b=-34.0 * pop_b - 6.0 * pop_f,
        ft_f=34.0 * pop_f,
        ft_b=34.0 * pop_b,
    )


def crouch(lt: float, _duration: float = 1.0):
    """Curious low crouch inspecting something ahead."""
    k = _s(min(1.0, lt / 0.45))
    bob = math.sin(lt * 2.2)
    return P(
        lean=2.0 + 22.0 * k + 1.5 * bob,
        head=-8.0 * k + 3.0 * bob,
        ua_f=42.0 * k,
        la_f=68.0 * k + 4.0 * bob,
        ua_b=18.0 * k,
        la_b=46.0 * k,
        th_f=44.0 * k + 2.0 * bob,
        sh_f=-48.0 * k - 2.0 * bob,
        th_b=36.0 * k,
        sh_b=-42.0 * k,
        ft_b=14.0 * k,
    )


def stretch(lt: float, duration: float = 2.0):
    """Refreshing full-body skyward stretch with gentle arch."""
    u = min(1.0, lt / max(1.0, duration))
    k = math.sin(u * math.pi) ** 0.7
    return P(
        lean=-8.0 * k,
        head=-26.0 * k,
        ua_f=4.0 + 162.0 * k,
        la_f=8.0 + 168.0 * k,
        ua_b=-4.0 + 150.0 * k,
        la_b=4.0 + 158.0 * k,
        th_f=4.0, sh_f=-4.0, th_b=-4.0, sh_b=-4.0,
        ft_f=10.0 * k, ft_b=10.0 * k,
    )


def salute(lt: float, _duration: float = 1.0):
    """Crisp playful salute with subtle proud lean."""
    k = _s(min(1.0, lt / 0.28))
    q = P(
        lean=-2.5 * k,
        head=-6.0 * k,
        ua_f=2.0 + 68.0 * k,
        la_f=6.0 + 166.0 * k,
        ua_b=-6.0 * k,
        la_b=8.0 * k,
        th_f=4.0, sh_f=-5.0,
    )
    return with_idle_life(q, lt, weight=0.4)


POSES = {
    # Living classic poses (100% backward compatible names)
    "stand": stand,
    "think": think,
    "look_up": look_up,
    "point": point,
    "shrug": shrug,
    "read": read,
    "bow": bow,
    "hold": hold,
    "wave": wave,
    "reflect": reflect,
    "heart": heart,
    "breathe": breathe,
    "reach": reach,
    "cross_arms": cross_arms,
    "work": work,
    # Level 1 dynamic human / dance / expressive clips
    "dance": dance_groove,
    "dance_groove": dance_groove,
    "celebrate": celebrate,
    "jump": celebrate,
    "explain": explain,
    "clap": clap,
    "run": run,
    "nod": nod,
    "shake_head": shake_head,
    "moonwalk": moonwalk,
    "crouch": crouch,
    "stretch": stretch,
    "salute": salute,
}


def _make_lazy_mocap(clip_name: str):
    """Lazy-load a bundled CMU MoCap clip on first frame so module import stays instant."""
    holder = {"fn": None}

    def _pose(lt: float, duration: float = 1.0) -> dict:
        fn = holder["fn"]
        if fn is None:
            fn = load_mocap_pose(clip_name, loop=True)
            holder["fn"] = fn
        return fn(lt, duration)

    _pose.__name__ = clip_name
    return _pose


for _move in PULSE_MOVES:
    POSES[_move] = side_pose(_move)

for _clip in BUNDLED_CLIPS:
    POSES[_clip] = _make_lazy_mocap(_clip)


def resolve(pose):
    """Resolve a named pose (including ``mocap_*`` and ``bvh:<path>``) while preserving dicts/callables."""
    if isinstance(pose, str):
        if pose.startswith("bvh:"):
            return load_mocap_pose(pose, loop=True)
        try:
            return POSES[pose]
        except KeyError as exc:
            raise ValueError(f"unknown robot pose {pose!r}; choose one of {sorted(POSES)}") from exc
    return pose
