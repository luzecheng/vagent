"""Continuous world-space foot locks, body compression and trailing response (metres, seconds)."""
from math import cos, sin, pi, floor, exp


def ease(t, a, b):
    u = min(1., max(0., (t-a)/(b-a)))
    return u*u*(3-2*u)


def pulse(t, center, width):
    return exp(-((t-center)/width)**2)


def ring(t, start, hz=2.3, decay=6.):
    x = max(0, t-start)
    return sin(x*hz*2*pi) * exp(-x*decay)


def mix(a, b, u):
    return a + (b-a)*u


def clock(config):
    g, e = config['gait'], config['events']
    n = g['steps']
    # The last stride takes longer as weight transfers to the braking foot.
    return dict(e, steps=[e['stop']*(i+.10+.55*(i/n)**6)/(n+.65) for i in range(n)]+[e['stop']])


def walk(t, config):
    g, ev = config['gait'], clock(config)
    n, length, stance = g['steps'], g['stride'], g['stance']
    beats = ev['steps']
    i = min(n-1, max(0, sum(at <= t for at in beats)-1))
    phase = min(n+.65, i+(t-beats[i])/(beats[i+1]-beats[i]))
    run = 1-ease(phase, n-1, n+.33)
    # Stop on the mark. The penultimate foot stays behind for a staggered stance.
    x = (phase-n+.28)*length*(1-ease(phase,n-.56,n+.32))
    feet = []
    for side in (0, 1):
        k = floor((phase-side)*.5)*2+side
        f = phase-k
        def mark(j):
            return min(j-n+.63, .42)*length
        u = min(1., max(0., (f-stance)/(2-stance))) if k < n-1 else 0.
        h = g['lift']*sin(pi*u)**2
        feet.append((mix(mark(k), mark(k+2), ease(u,0,1)), (2*side-1)*.058, h))
    brake = pulse(t,ev['stop'],.145)
    bounce = ring(t,ev['stop'],2.35,4.8)
    wave = lambda p: cos(2*pi*(p-.18))
    return dict(x=x, feet=feet, run=run, brake=brake, bounce=bounce,
                bob=-.019*wave(phase)*run-.036*brake+.027*bounce+.003*sin(t*4),
                weight=cos(pi*(phase-.15))*run, roll=sin(pi*phase)*run,
                squash=1-.027*wave(phase)*run-.089*brake+.032*bounce,
                trail=wave(phase-g['lag']*n/ev['stop'])*run,
                swing=sin(pi*(phase-.33))*run)


def flight(origin, velocity, age, gravity=9.81):
    return (origin[0]+age*velocity[0], origin[1]+age*velocity[1],
            origin[2]+age*(velocity[2]-.5*gravity*age))
