"""Analytic, random-access motion. SI length/time, kg, N/m and dimensionless damping ratio."""
from dataclasses import dataclass, asdict
from math import cos, exp, isfinite, pi, sin, sqrt


@dataclass(frozen=True)
class Physics:
    stiffness: float = 535.
    damping: float = .205
    elasticity: float = .95
    mass: float = 1.
    overshoot: float = .34
    follow_delay_frames: int = 4
    squash_factor: float = .2
    stretch_factor: float = 1.14
    gravity: float = 9.81
    anticipation: float = .13

    def __post_init__(self):
        if any(type(x) not in (int,float) or not isfinite(x) for x in asdict(self).values()):
            raise ValueError('Motion parameters must be finite')
        if not (.001<=self.mass<=1000 and 0<self.stiffness<=1.e6 and 0<self.gravity<=100):
            raise ValueError('Invalid mass, stiffness or gravity')
        if not (0<self.damping<=4 and 0<=self.elasticity<=1 and 0<=self.overshoot<=1):
            raise ValueError('Invalid spring limits')
        if not (0<=self.squash_factor<.8 and 1<=self.stretch_factor<=2 and 0<=self.anticipation<=.5):
            raise ValueError('Invalid deformation limits')
        if type(self.follow_delay_frames)!=int or self.follow_delay_frames<0:
            raise ValueError('Expected a nonnegative whole frame delay')

    @property
    def frequency(self):
        return sqrt(self.stiffness/self.mass)

    def response(self,seconds):
        """Unit step, including the critical and overdamped limits.

        Elasticity blends the oscillatory response with a monotone reference.
        Smoothly saturate positive excursions instead of clipping at the peak.
        """
        if seconds<=0:return 0.
        z=self.damping
        u=self.frequency*seconds
        ref=1-(1+u)*exp(-u)
        if abs(z-1)<1.e-6:return ref
        if z>1:
            r=sqrt(z*z-1)
            a,b=z-r,z+r
            return 1-(b*exp(-a*u)-a*exp(-b*u))/(b-a)
        r=sqrt(1-z*z)
        q=1-exp(-z*u)*(cos(r*u)+z/r*sin(r*u))
        x=ref+self.elasticity*(q-ref)
        if x<=1:return x
        excess=x-1
        return 1+self.overshoot*excess/sqrt(self.overshoot**2+excess**2)

    def impulse(self,seconds):
        """Unforced oscillation after an impulse with unit initial velocity in natural time."""
        if seconds<=0:return 0.
        u=seconds*self.frequency
        z=self.damping
        if abs(z-1)<1.e-6:return self.elasticity*u*exp(-u)
        if z>1:
            r=sqrt(z*z-1)
            return self.elasticity*(exp(-(z-r)*u)-exp(-(z+r)*u))/(2*r)
        r=sqrt(1-z*z)
        return self.elasticity*exp(-z*u)*sin(r*u)/r

    def scale(self,force):
        """Compression is negative. Preserve volume while scaling about the support plane."""
        z=1+self.squash_factor*min(0,max(-1,force))+(self.stretch_factor-1)*min(1,max(0,force))
        return (z**-.5,z**-.5,z)

    def flight(self,age,frames,fps=30):
        if frames<=0 or fps<=0:raise ValueError('Invalid flight time')
        t=min(frames,max(0,age))/fps
        return .5*self.gravity*t*(frames/fps-t)

    def follow(self,driver,frame,fps=30,lag=None):
        """Causal convolution of a scalar driver with the step response.

        Evaluate from the baseline each time so arbitrary frame ranges and
        reverse scrubbing agree with a continuous run.
        """
        end=frame-(self.follow_delay_frames if lag is None else lag)
        x=driver(0)
        y=x
        for i in range(1,end+1):
            z=driver(i)
            y+=(z-x)*self.response((end-i+1)/fps)
            x=z
        return y

    def balance(self,force,height,base_radius):
        """Quasi-static transfer: clamp the projected centre of mass to the support."""
        if height<0 or base_radius<0:raise ValueError("Invalid support geometry")
        return max(-base_radius,min(base_radius,force*height/(self.mass*self.gravity)))


def ease(x):
    u=max(0.,min(1.,x))
    return u**3*(10-15*u+6*u*u)


def progress(frame,start,stop):
    if stop<=start:raise ValueError("Gesture needs positive time")
    return ease((frame-start)/(stop-start))


def arc(a,b,u,offset):
    if len(a)!=len(b) or len(offset)!=len(a):raise ValueError('Mismatched vectors')
    q=ease(u)
    return tuple(x+(y-x)*q+4*q*(1-q)*h for x,y,h in zip(a,b,offset))


def anticipate(u,amount,windup=.22):
    if not 0<windup<1:raise ValueError("Invalid windup")
    return -amount*ease(u/windup)+(1+amount)*ease((u-windup)/(1-windup))
