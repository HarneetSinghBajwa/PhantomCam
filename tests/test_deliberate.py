"""Synthetic camera observations for Lab. No devices or personal landmarks."""
from itertools import product
import numpy as np
import pytest

from app.control import EFFECTS
from app.gestures import Gestures, depth_features
from app.profiles import PROFILES, lab_profile
from tests.landmarks import snap, pair, trace

FPS=(8,10,12,15,20,24,30)
CONTACT,FLICK=[h[0]+[265,30] for h in snap()]
LOADED=(.17,1.35,.9,.7,.6,.6,.7)
FOLDED=(.72,1.,.61,.7,.34,.6,.7)
FACE=(640,230,115,145)

def lab():
    return Gestures(True,lab_profile({}))

def observe(g,t,a=CONTACT,depth=LOADED,right=.95,face=FACE,hidden=False):
    return g.update([a] if a is not None else [],t,EFFECTS,hidden,
                    depths={id(a):depth},rights={id(a):right},face=face)

def prepare(g,hidden=False):
    for i in range(16):
        result=observe(g,i/20,hidden=hidden)
        assert not result.name
        if i<10:
            assert result.progress<1
    assert result.reason=="ready" and result.progress==1

@pytest.mark.parametrize("hidden",[False,True])
@pytest.mark.parametrize("fps",FPS)
def test_hold_then_snap_once(fps,hidden):
    g=lab()
    for i in range(fps+1):
        r=observe(g,i/fps,hidden=hidden)
        assert not r.name
        assert (r.reason=="ready") == (i/fps>=.5)
    assert observe(g,1+1/fps,FLICK,FOLDED,hidden=hidden).name=="Particles"
    for i in range(2,2*fps):
        assert not observe(g,1+i/fps,FLICK,FOLDED,hidden=hidden).name

@pytest.mark.parametrize("duration",[.175,.35,.48,.499])
def test_early_flick_never_triggers(duration):
    g=lab()
    for t in np.linspace(0,duration,16):
        assert observe(g,t).reason!="ready"
    for i in range(1,12):
        assert not observe(g,duration+i*.07,FLICK,FOLDED).name

def test_holding_never_fires_and_times_out():
    g=lab()
    expired=[]
    for i in range(800):
        r=observe(g,i*.05)
        assert not r.name
        if r.reason=="expired":
            expired.append(i)
    assert expired==[51] and g.locked
    assert not observe(g,40,FLICK,FOLDED).name

def test_duplicate_and_missing_samples_cannot_complete_hold():
    g=lab()
    for i in range(11):
        r=observe(g,i*.05,None if i==7 else CONTACT)
        assert not observe(g,i*.05).name
    assert r.reason!="ready"
    assert not observe(g,.6,FLICK,FOLDED).name
    g=lab()
    for i in range(25):
        assert observe(g,i*.05,CONTACT if i%4==0 else None).reason!="ready"

def test_sideways_requires_corroboration_and_allows_a_short_gap():
    g=lab()
    prepare(g)
    assert not observe(g,.85,None).name
    assert not observe(g,.95,None).name
    assert not observe(g,1.05,CONTACT,FOLDED).name
    assert observe(g,1.15,CONTACT,FOLDED).name=="Particles"
    g=lab()
    prepare(g)
    assert not observe(g,.85,CONTACT,FOLDED).name
    assert not observe(g,.95,CONTACT,LOADED).name
    assert not observe(g,1.05,CONTACT,LOADED).name

def test_stale_finish_and_changed_identity():
    for kind in ("missing","switch","face","side","wrist"):
        g=lab()
        prepare(g)
        if kind=="missing":
            for i in range(1,7):
                observe(g,.75+i*.1,None)
            t=1.45
        else:
            t=.95
            observe(g,.85,CONTACT+[200,0] if kind=="wrist" else CONTACT,
                    right=-.96 if kind=="switch" else .96,
                    face=(860,330,100,110) if kind=="face" else
                         (1080,200,100,100) if kind=="side" else FACE)
        for i in range(3):
            assert not observe(g,t+.1*i,FLICK,FOLDED).name

@pytest.mark.parametrize("right,face,shift,allowed",[
    (-.98,FACE,0,False),(.1,FACE,0,False),(.98,FACE,-400,False),
    (.98,(820,330,100,100),0,False),(.98,None,0,True),
    (.98,None,-400,False),(.98,(360,180,80,100),-340,True)])
def test_side_and_face(right,face,shift,allowed):
    g=lab()
    for i in range(11):
        observe(g,i/10,CONTACT+[shift,0],LOADED,right,face)
    assert bool(observe(g,1.1,FLICK+[shift,0],FOLDED,right,face).name)==allowed

def test_other_effects_still_work():
    for sign in ("Crow","Dove"):
        g=lab()
        assert [r.name for i in range(9) if (r:=g.update(pair(sign),i*.1,EFFECTS)).name]==[sign]
    for clockwise in (True,False):
        g=lab()
        assert any(g.update(h,t,EFFECTS,clockwise).name=="Portal" for t,h in trace("sparse",clockwise))

def rigid(angle,z):
    # Finger geometry stays fixed. Only the projection changes.
    xyz=np.array([[0,0,0],[-33,-19,-10],[-46,-62,-25],[-38,-97,-32],[-20,-124,z],
                  [-36,-92,0],[-40,-123,-26],[-38,-138,-52],[-38,-143,-72],
                  [0,-100,0],[-2,-131,-37],[-2,-137,-69],[0,-124,-91],
                  [24,-90,0],[27,-122,-20],[25,-116,-43],[19,-94,-53],
                  [45,-80,0],[50,-104,-14],[47,-103,-35],[40,-83,-45]],float)
    c,s=np.cos(np.deg2rad(angle)),np.sin(np.deg2rad(angle))
    world=xyz@np.array([[1,0,0],[0,c,s],[0,-s,c]])
    return world[:,:2]+[860,525],depth_features(world/1000)

def test_378_rigid_rotations():
    old_hits=0
    for fps,angle,duration,z in product(FPS,(10,15,20,25,30,35),(.1,.2,.4),(-32,-65,-80)):
        old=Gestures(True,PROFILES["Meeting"])
        candidate=lab()
        fired=False
        for i in range(2*fps+1):
            t=i/fps
            a,d=rigid(angle*np.clip((t-1)/duration,0,1),z)
            fired |= bool(observe(old,t,a,d).name)
            assert not observe(candidate,t,a,d).name,(fps,angle,duration,z)
        old_hits+=fired
    assert old_hits==77


def test_private_screen_capture_time_and_control_scoring():
    from app.gesture_check import SnapTrials
    from app.gestures import Result
    e=SnapTrials(10,screen=True)
    e.command(("trials",),None,0)
    assert not e.output_allowed
    for i in range(10):
        start=i*10.
        e.command(("attempt",),None,start)
        c=e.results[-1][1]
        match=Result("Particles",reason="flick",reference="snap")
        e.observe_result(start+1.05,match,[CONTACT])
        e.observe_result(start+6.15,match,[CONTACT])
        assert not c["matched"] and not c["r4_snap"]
        if i!=8:
            for j in range(3):
                e.observe_result(start+1.2+j*.1,Result(reason="contact"),[CONTACT])
        if i<5 or i==9:
            e.observe_result(start+6.02,match,[CONTACT])
            assert c["response_ms"]==4920 and c["r4_snap"]==1
        e.tracking(None,start+6.4,start+6.4)
        assert c["correct"]==int(i<8)
        assert c["unobserved"]==int(i==8)
        assert c["false_activation"]==int(i==9)
    assert e.finished and not e.output and not e.s.busy

def test_face_cache_mirrors_then_expires(monkeypatch):
    from types import SimpleNamespace
    from app.vision import Vision
    import app.vision as vision
    v=Vision()
    face=[SimpleNamespace(x=.16,y=.2),SimpleNamespace(x=.34,y=.5)]
    data=SimpleNamespace(face_landmarks=[face])
    monkeypatch.setattr(vision,"image",lambda f:f)
    v.tasks["face"]=SimpleNamespace(detect=lambda f:data)
    f=np.zeros((20,20,3),np.uint8)
    zone=v.exclusion_zone(f,1)
    assert zone[0]==pytest.approx(960) and zone[1]==pytest.approx(252)
    data.face_landmarks=[]
    assert v.exclusion_zone(f,1.3)==zone
    assert v.exclusion_zone(f,1.51) is None

@pytest.mark.parametrize("fps",FPS)
def test_slow_finger_motion(fps):
    g=lab()
    for i in range(2*fps+1):
        t=i/fps
        a=CONTACT.copy()
        a[12,1]+=min(36,max(0,t-1)*60)
        a[4,0]-=min(60,max(0,t-1)*95)
        assert not observe(g,t,a,()).name

def test_screen_uses_live_classifier_and_never_connects():
    from app.gesture_check import SnapTrials
    from tests.test_pipeline import ReplayHands
    class Replay(ReplayHands):
        def submit(self,frame,epoch,enabled,hidden,stamp,prearmed=False):
            if self.epoch!=epoch:
                self.g=Gestures(prearmed,self.profile)
                self.epoch=epoch
            a=self.observed
            r=observe(self.g,stamp,a,FOLDED if a is FLICK else LOADED)
            self.answer.put((epoch,stamp,r,[a],None))
    e=SnapTrials(10,screen=True)
    e.profile=lab_profile({})
    e.hands=Replay()
    e.command(("trials",),None,10.)
    e.command(("attempt",),None,10.)
    for i in range(40):
        t=10.+i/20
        e.hands.observed=CONTACT
        e.tracking(None,t,t)
    assert e.last_reason=="ready" and e.snap_progress==1.
    e.hands.observed=FLICK
    e.tracking(None,12.,12.)
    assert e.results[-1][1]["matched"]==1
    assert e.rehearsal is None and not e.s.busy
