import pytest
import numpy as np
from app.crow import CrowSearch
from app.control import EFFECTS
from app.gestures import Gestures, seal
from app.gesture_check import CrowTrials
from app.gestures import Result, crow_rejection
from app.vision import Vision
from tests.landmarks import pair
from tests.test_pipeline import ReplayHands


@pytest.mark.parametrize("gap,valid",[(.241,True),(.33,True),(.39,False)])
def test_resume_does_not_credit_missing_time(gap,valid):
    g=Gestures(True)
    hands=pair("Crow")
    for i in range(5):
        assert not g.update(hands,1+i*.08,EFFECTS).name
    assert not g.update(hands[:1],1.52,EFFECTS).name
    t=1.32+gap
    assert not g.update(hands,t,EFFECTS).name
    assert bool(g.update(hands,t+.16,EFFECTS).name)==valid


def test_empty_frame_blocks_extended_recovery():
    g=Gestures(True)
    for i in range(5):
        g.update(pair("Crow"),1+i*.08,EFFECTS)
    g.update([],1.48,EFFECTS)
    g.update(pair("Crow"),1.64,EFFECTS)
    assert g.hits==1


def test_flow_requires_both_hands_and_expires():
    search=CrowSearch()
    a,b=pair("Crow")
    image=np.random.default_rng(44).integers(0,256,(360,640,3),dtype=np.uint8)
    assert search.track(image,[a],10) is None
    search.track(image,[a,b],100)
    for ms in range(160,821,60):
        assert search.track(image,[a],ms) is not None
    assert search.track(image,[a],880) is None
    search.track(image,[a,b],900)
    assert search.track(image,[],950) is None
    assert search.track(np.zeros_like(image),[a],1000) is None
    search.reset()
    assert search.track(image,[a],1060) is None


def test_search_retries_once_then_moves_on():
    search=CrowSearch()
    hands=pair("Crow")
    search.follow(hands,100)
    working=search.choose(100)
    search.outcome(working,100,True)
    for t in (160,220):
        assert search.choose(t)==working
        search.outcome(working,t,False)
    assert search.choose(280)!=working
    search.follow([],540)
    assert search.center is None
@pytest.mark.parametrize("fps",[8,10,12,15,20,30])
def test_convergence_with_occlusion_and_release(fps):
    g=Gestures(True)
    seen=[]
    rng=np.random.default_rng(7)
    for i in range(fps*3):
        a,b=pair("Crow")
        gap=max(0,260-i*520/fps)
        a[:,0]-=gap
        b[:,0]+=gap
        hands=[h+rng.normal(0,.7,h.shape) for h in (a,b)]
        if i==round(.7*fps):
            hands=hands[:1]
        result=g.update(hands,10+i/fps,EFFECTS)
        if result.name:
            seen.append(result.name)
    assert seen==["Crow"]
    for lost in ([],[a],[a,a]):
        g=Gestures(True)
        for i in range(2*fps):
            assert not g.update([a,b] if i<2 else lost,20+i/fps,{"Crow"}).name


def test_five_private_attempts():
    e=CrowTrials()
    assert not e.output_allowed
    e.hands=ReplayHands()
    e.command(("trials",),None,1.)
    for i in range(5):
        start=10.*(i+1)
        e.command(("attempt",),None,start)
        assert e.slot==i+1 and ("Dove" in e.gesture_effects())==(i in (2,3))
        for j in range(66):
            t=start+j*.1
            e.hands.observed=pair("Crow") if j>=12 and i!=2 else []
            e.tracking(None,t,t)
        c=e.results[-1][1]
        assert c["complete"] and c["matched"]==int(i!=2)
        assert c["timeout"]==int(i==2)
        assert e.rehearsal is None and not e.s.busy
    assert e.finished


def test_crop_and_stale_diagnostics():
    v=Vision()
    v.checks=[]
    a,b=pair("Crow")
    v.inspect_pair("main",[a])
    v.inspect_pair("crop",[a,b])
    assert v.checks==["main_1","crop_2","crop_valid"]
    assert crow_rejection(a,a,1280,720)=="wrists"
    e=CrowTrials()
    e.command(("trials",),None,2.)
    e.command(("attempt",),None,3.)
    e.observe_delivery(4.2,Result("Crow"),.241,False)
    assert e.results[-1][1]["stale_crow"]==1
    assert not e.results[-1][1]["matched"]
