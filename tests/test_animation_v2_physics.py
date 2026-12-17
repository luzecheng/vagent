import math
import pytest
from vagent.animation.v2.physics import Physics,anticipate,arc,ease,progress


def test_momentum_overshoot_volume_and_support():
    p=Physics()
    trace=[p.response(i/30) for i in range(100)]
    assert trace[0]==0 and 1.1<max(trace)<1+p.overshoot and abs(trace[-1]-1)<1.e-5
    assert Physics(mass=3).response(.05)<p.response(.05)
    for f in [-2,-.5,0,.75,1]:
        assert math.prod(p.scale(f))==pytest.approx(1)
    assert p.flight(0,8)==p.flight(8,8)==0
    assert p.flight(3,8)==pytest.approx(p.flight(5,8))
    assert p.balance(-200,.4,.1)==-.1
    assert p.balance(1,.4,.2)>Physics(mass=2).balance(1,.4,.2)


@pytest.mark.parametrize('d',[1.,1.01,2.2])
def test_heavy_damping(d):
    p=Physics(damping=d)
    xs=[p.response(i/30) for i in range(100)]
    assert xs==sorted(xs) and xs[-1]<=1 and xs[0]==0
    assert p.impulse(-.1)==0 and p.impulse(10)<.001


def test_follow_lag_seek_and_anticipation():
    p=Physics(follow_delay_frames=3)
    fn=lambda i: progress(i,0,5)
    assert p.follow(fn,3)==0 and p.follow(fn,4)>0
    assert p.follow(fn,100)==pytest.approx(1,abs=.001)
    assert p.follow(fn,4)==p.follow(fn,4)
    assert ease(0)==0 and ease(1)==1 and ease(.5)==.5
    assert anticipate(.22,.15)==pytest.approx(-.15)
    assert anticipate(1,.15)==pytest.approx(1)
    assert arc((0,0),(1,0),.5,(0,1))==(.5,1.)


@pytest.mark.parametrize('k,x',[('follow_delay_frames',.7),('elasticity',2),('damping',0),
    ('mass',-1),('stiffness',float('nan')),('stretch_factor',.4),('squash_factor',1)])
def test_invalid(k,x):
    with pytest.raises(ValueError):Physics(**{k:x})
