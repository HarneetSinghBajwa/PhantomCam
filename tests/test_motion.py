import numpy as np
import pytest
import math
from app.gestures import Gestures
from app.profiles import PROFILES
from app.control import EFFECTS
from tests.landmarks import point, pair as sign_pair, trace, snap

def ready():
    g=Gestures(profile=PROFILES["Classic"])
    for n in range(12):
        g.update([],n/30,{"Crow"})
    return g

@pytest.mark.parametrize("spin,hidden,fire",[(1,True,True),(-1,False,True),(-1,True,False),(1,False,False)])
def test_direction(spin,hidden,fire):
    g=ready()
    actions=[]
    for n in range(41):
        t=n/40*math.tau*spin
        a=point(640+138*math.cos(t),330+138*math.sin(t))
        r=g.update([a],.4+n/30,{"Portal"},hidden)
        if r.name:
            actions.append(r.name)
    assert actions==(["Portal"] if fire else [])

def test_incomplete_and_ordinary_motion():
    for radius,turns in [(25,1),(155,.71),(183,0)]:
        g=ready()
        for n in range(53):
            angle=turns*n/52*math.tau
            a=point(530+radius*math.cos(angle),300+radius*math.sin(angle))
            assert not g.update([a],.4+n/30,{"Portal"},True).name

def test_seal_hold_and_release():
    g=ready()
    pair=[point(625,340),point(658,340)]
    actions=[g.update(pair,.4+n/30,{"Crow"}).name for n in range(64)]
    assert actions.count("Crow")==1
    for n in range(14):
        g.update([],2.55+n/30,{"Crow"})
    assert any(g.update(pair,3+n/30,{"Crow"},True).name=="Crow" for n in range(25))

def test_occlusion_without_repeated_sign():
    g=ready()
    g.update([point(625,340),point(658,340)],.4,{"Crow"})
    for i in range(1,24):
        assert not g.update([], .4+i/30, {"Crow"}).name

def test_wings():
    g=ready()
    pair=sign_pair("Dove")
    assert sum(g.update(pair,.4+i/30,{"Dove","Crow"}).name=="Dove" for i in range(42))==1

def test_snap():
    g=ready()
    a=point(620,330)
    a[4]=a[12]=[580,355]
    assert not g.update([a],.4,{"Particles"}).name
    a[12]=[615,438]
    assert g.update([a],.466,{"Particles"}).name=="Particles"

def test_pinch_is_not_snap():
    g=ready()
    a=point(620,330)
    a[4]=a[12]=[580,355]
    g.update([a],.4,{"Particles"})
    a[4]=[650,340]
    assert not g.update([a],.45,{"Particles"}).name
    a[12]=[615,438]
    assert not g.update([a],.72,{"Particles"}).name


@pytest.mark.parametrize("clockwise", [False, True])
@pytest.mark.parametrize("case", ["clean", "missing", "pose", "extra", "thumb", "slow",
                                  "approach", "gap", "dropout", "wobble", "sparse"])
def test_portal_recovery(case, clockwise):
    g = ready()
    results = [g.update(hands, t, EFFECTS, clockwise) for t, hands in trace(case, clockwise)]
    if case in ("missing", "pose", "extra", "dropout"):
        assert len(results[22].trail) >= len(results[19].trail) > 0
    actions = [r for r in results if r.name]
    assert [r.name for r in actions] == ["Portal"]
    assert np.allclose(actions[0].origin, [640, 330], atol=22)


@pytest.mark.parametrize("case", ["lost", "partial", "open", "stale", "backtrack"])
def test_bad_trace_cannot_fire(case):
    g = ready()
    for t, hands in trace(case):
        assert not g.update(hands, t, EFFECTS).name


@pytest.mark.parametrize("name", ["Crow", "Dove"])
def test_hold_survives_blips_but_needs_visible_finish(name):
    g = ready()
    pair = sign_pair(name)
    actions = []
    for n in range(30):
        visible = n % 6 != 4
        r = g.update(pair if visible else [], .4+n/30, EFFECTS)
        if r.name:
            assert visible
            actions.append(r.name)
    assert actions == [name]

def test_pointer_continues_past_other_hand_and_order_swaps():
    g = ready()
    actions = []
    resting = point(990, 300)
    resting[8] = resting[6]
    for i, (t, hands) in enumerate(trace("sparse")):
        if i >= 4:
            hands.insert(i % 2, resting)
        result = g.update(hands, t, EFFECTS)
        if result.name:
            actions.append(result.name)
    assert actions == ["Portal"]

def test_duplicate_observation_does_not_reset_or_double_count():
    g = ready()
    actions = []
    for t, hands in trace("sparse"):
        for _ in range(2):
            r = g.update(hands, t, EFFECTS)
            if r.name:
                actions.append(r.name)
    assert actions == ["Portal"]

@pytest.mark.parametrize("delay", [.105, .21, .25])
def test_snap_recovers_brief_tracking_gap(delay):
    g = ready()
    contact, release = snap()
    g.update(contact, .4, EFFECTS)
    g.update([], .4 + delay/2, EFFECTS)
    assert g.update(release, .4+delay, EFFECTS).name == "Particles"

def test_slightly_separated_pads_require_stable_preparation():
    g = ready()
    contact, release = snap()
    contact[0][4] -= [25, 0]
    for n in range(3):
        assert not g.update(contact, .4+n*.1, EFFECTS).name
    assert g.update(release, .71, EFFECTS).name == "Particles"

@pytest.mark.parametrize("case", ["thumb_only","whole_hand","stale","scale","other_hand",
                                  "opening","disabled","ambiguous","weak_contact"])
def test_no_false_snap(case):
    g=ready()
    prep, finish=snap()
    a=prep[0]
    b=finish[0]
    enabled={"Crow"} if case=="disabled" else EFFECTS
    if case=="weak_contact":
        a[4]-=[25,0]
    if case=="thumb_only":
        b[12]=a[12]
        b[4]+=[70,0]
    if case=="whole_hand":
        b[:]=a+[25,30]
    if case=="scale":
        b[:]=(b-b[0])*.5+b[0]
    if case=="other_hand":
        b[:]+=[250,0]
    if case=="opening":
        b[12]=a[12]+[25,-50]
    if case=="ambiguous":
        finish.append(b+[8,0])
    assert not g.update(prep,.4,enabled).name
    assert not g.update(finish,.71 if case=="stale" else .5,enabled).name

def test_snap_with_resting_second_hand():
    g=ready()
    other=point(950,300)
    other[8]=other[6]
    a,b=snap()
    assert g.update([other,*a],.4,EFFECTS).contact
    assert g.update([*b,other],.5,EFFECTS).name=="Particles"

def test_contact_during_transition_does_not_cross_into_new_phase():
    g=ready()
    prep,finish=snap()
    for i in range(5):
        assert not g.update(prep, .4+.1*i, set()).name
    assert not g.update(finish, .9, EFFECTS).name
