from copy import deepcopy
from vagent.animation.v2.timing import compile_sequence,current,place,PHASES
from vagent.animation.v2.project import EXAMPLES
import pytest,yaml

def config():
    return yaml.safe_load((EXAMPLES/'rebound.yaml').read_text())


def test_action_and_sound_share_clock():
    plans=[compile_sequence(config(),name) for name in [None,'brisk','classic','suspense']]
    assert plans[0]['frames']==270
    assert [next(b['end']-b['start'] for b in plan['beats'] if b['type']=='hold') for plan in plans]==[20,6,18,33]
    for plan in plans:
        assert set(x['type'] for x in plan['beats'])==set(PHASES)
        assert {x['character'] for x in plan['tracks']}=={'squirrel','duck'}
        pop=next(b for b in plan['beats'] if b['type']=='surprise')['start']
        assert current(plan,pop-1)['type']=='hold'
        assert current(plan,pop)['type']=='surprise'
        assert any(c['frame']==pop and c['camera']=='impact' for c in plan['cameras'])
        cues={x['sound']:x['sample'] for x in plan['audio']}
        assert cues['curl_pop']==pop*1600 and cues['brow']==(pop+4)*1600
    assert place(plans[0],[dict(id=3,start=7,end=12),dict(id=4,start=12,end=16)],210)[7]['shot']==4


def test_independent_story_seconds_repetition_and_reaction():
    doc={'comedy_sequence':dict(id='drip', beats=[
        dict(type='action',duration=.15,action='tap',repeat=6,intensity=.3,escalation=.12,sound='tap'),
        dict(type='reaction',duration=.8,character='visitor',emotion='surprised',delay_frames=2)])}
    plan=compile_sequence(doc)
    assert plan['frames']==51 and plan['beats'][1]['start']==5
    assert plan['tracks'][0]['start']==29
    assert plan['beats'][5]['intensity']==pytest.approx(.9)
    assert plan['audio'][-1]['gain']>plan['audio'][0]['gain']
    doc['comedy_sequence']['speed']=2
    assert compile_sequence(doc)['frames']==26


@pytest.mark.parametrize('bad',[{'duration':2},{'frames':-3},{'frames':0},{'type':'surpise'},
                                {'repeat':-1},{'speed':0},{'sounds':[{'sound':'cue','offset':700}]}])
def test_invalid_recipe(bad):
    doc=config()
    doc['comedy_sequence']['beats'][0].update(bad)
    with pytest.raises(ValueError):compile_sequence(doc)
