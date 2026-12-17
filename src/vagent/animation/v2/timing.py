"""Compile reusable visual comedy into integer frames, cue samples and independent acting tracks."""
from __future__ import annotations
from decimal import Decimal, ROUND_HALF_UP
from math import isfinite

PHASES=("setup","anticipation","action","hold","surprise","reaction","double_take","payoff")


def number(n,positive=True):
    if type(n) not in (float,int) or not isfinite(n) or n<0 or (positive and n==0):
        raise ValueError(f"Invalid quantity {n}")
    return Decimal(str(n))


def whole(n,lo=0):
    if type(n)!=int or n<lo:
        raise ValueError("Expected whole frames or repetitions")
    return n


def quantize(value):
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


def compile_sequence(document,variant=None,*,fps=30,sample_rate=48000):
    """Quantize cumulative boundaries, not individual durations. All out points are exclusive."""
    seq=document['comedy_sequence']
    if not seq['id'] or not seq['beats']:raise ValueError("Expected a named sequence")
    whole(fps,1);whole(sample_rate,1)
    variants=seq.get("variants",{})
    if variant is not None and variant not in variants:raise ValueError("Unknown rhythm variant")
    override=variants[variant] if variant is not None else {}
    changes=override.get("beats",{})
    speed=number(seq.get("speed",1))*number(override.get("speed",1))
    clock=Decimal(0)
    beats=[];audio=[];tracks=[];cameras=[];names=set()
    for i,source in enumerate(seq['beats']):
        key=source.get('id',f'b{i+1}')
        if key in names:raise ValueError(f"Duplicate beat {key}")
        names.add(key)
        beat=source|changes.get(key,{})
        if beat['type'] not in PHASES or ('frames' in beat)==('duration' in beat):
            raise ValueError("Each beat needs one timing unit and a known phase")
        span=(Decimal(whole(beat['frames'],1)) if 'frames' in beat else number(beat["duration"])*fps)
        span=span/speed/number(beat.get('speed',1))
        repeat=whole(beat.get("repeat",1),1)
        if repeat>100:raise ValueError("Repeat count exceeds 100")
        for take in range(repeat):
            start=quantize(clock)
            clock+=span
            stop=quantize(clock)
            if stop<=start:raise ValueError(f"Sub-frame beat {key}")
            level=min(1.,float(number(beat.get('intensity',1),False)+take*number(beat.get('escalation',0),False)))
            label=key if not take else f"{key}.{take+1}"
            beats.append(dict(id=label,type=beat['type'],action=beat.get('action',''),start=start,
                end=stop,intensity=level,take=take+1,character=beat.get('character')))
            if beat.get('camera'):
                cut=start-whole(beat.get('camera_lead_frames',0))
                if cut<0 or (cameras and cut<=cameras[-1]['frame']):
                    raise ValueError('Camera cuts must be ordered')
                cameras.append(dict(frame=cut,camera=beat['camera'],beat=label))
            reactions=list(beat.get('reactions',[]))
            if beat.get('emotion'):
                reactions.insert(0,{k:beat[k] for k in ('character','emotion','delay_frames','delays',
                    'transition','release','duration_frames','parts') if k in beat})
            for r in reactions:
                at=start+whole(r.get('delay_frames',0))
                length=whole(r.get('duration_frames',stop-start),1)
                transition=whole(r.get('transition',min(3,length)))
                release=whole(r.get('release',0))
                if not r.get('character') or not r.get('emotion') or transition+release>length:
                    raise ValueError(f'Invalid reaction in {key}')
                delays={k:whole(v) for k,v in r.get('delays',{}).items()}
                tracks.append(dict(beat=label,start=at,duration=length,character=r['character'],
                    emotion=r['emotion'],delays=delays,transition=transition,release=release,
                    intensity=min(1.,level*float(number(r.get('intensity',1),False))),parts=r.get('parts')))
            sounds=beat.get('sounds',[])
            if 'sound' in beat:sounds=[beat['sound'],*sounds]
            for cue in sounds:
                cue={'sound':cue} if isinstance(cue,str) else cue.copy()
                frame=start+whole(cue.pop('offset',0))
                if not cue.get('sound'):raise ValueError('Missing sound')
                if 'reaction' in cue:
                    part=cue.pop('part')
                    role=cue.pop('reaction')
                    linked=next((t for t in tracks if t['beat']==label and t['character']==role),None)
                    if not linked:raise ValueError('No matching reaction for sound')
                    frame+=linked['start']-start+linked['delays'].get(part,0)
                if repeat>1:cue['gain']=cue.get('gain',.28)*(.5+.5*level)
                audio.append(dict(cue,beat=label,frame=frame,sample=quantize(Decimal(frame*sample_rate)/fps)))
    end=quantize(clock)
    if len({b['id'] for b in beats})!=len(beats) or changes.keys()-names:
        raise ValueError("Unknown or ambiguous beat override")
    if any(c['frame']>=end for c in audio) or any(t['start']+max(t['delays'].values(),default=0)>=end for t in tracks):
        raise ValueError("Event past the end of the sequence")
    return dict(id=seq['id'],variant=variant,fps=fps,frames=end,beats=beats,
        audio=sorted(audio,key=lambda c:c['frame']),tracks=tracks,cameras=cameras)


def current(plan,frame):
    if not 0<=frame<plan['frames']:raise ValueError('Frame outside the compiled clock')
    return next(b for b in plan['beats'] if b['start']<=frame<b['end'])


def place(plan,shots,offset):
    """Map a local clock onto a contiguous part of an existing shot board."""
    origin=whole(offset)
    if not shots or origin<int(shots[0]['start']*plan['fps']) or origin+plan['frames']>round(shots[-1]['end']*plan['fps']):
        raise ValueError('Clip does not fit the board')
    return [dict(b,episode_frame=b['start']+origin,shot=next(s['id'] for s in shots
                if s['start']*plan['fps']<=b['start']+origin<s['end']*plan['fps'])) for b in plan['beats']]
