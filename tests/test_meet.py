"""Camera-free checks for the meeting pipeline."""
from types import SimpleNamespace
import numpy as np
import pytest

from app.capture import recommend
from app.control import EFFECTS
from app.engine import Engine
from app.gestures import Gestures,Result
from app.health import Health
from app.profiles import PROFILES,resolve,Calibration
from tests.landmarks import snap, point, pair


@pytest.mark.parametrize("fps",[8,10,12,15,20,24,30])
@pytest.mark.parametrize("profile",["Meeting","Low FPS","Responsive"])
@pytest.mark.parametrize("missed",[0,1,2])
def test_noisy_snap_after_incomplete_portal(fps,profile,missed):
    # Meeting can recover a sustained finish at 8 FPS. Responsive is flick-only.
    if profile=="Responsive" and (missed+1)/fps>.27:
        expected=False
    else:
        expected=True
    g=Gestures(True,resolve(profile))
    rng=np.random.default_rng(20261215)
    a,b=snap()
    seq=[[point(540+i*11,300)] for i in range(5)] + [a]*5 + [[]]*missed + [b]*2
    names=[]
    for i,h in enumerate(seq):
        noisy=[v+rng.normal(0,.6,v.shape) for v in h]
        result=g.update(noisy,1+i/fps,EFFECTS)
        if result.name:
            names.append(result.name)
    assert names==(["Particles"] if expected else [])
    if profile=="Meeting" and fps==8 and missed==2:
        assert result.reason=="held_finish"


@pytest.mark.parametrize("name",list(PROFILES))
def test_crow_overlap_and_no_return_on_static_hold(name):
    g=Gestures(True,resolve(name))
    a,b=pair("Crow")
    a[4]=a[12]
    actions=[g.update([a,b],1+i*.1,EFFECTS).name for i in range(40)]
    assert [x for x in actions if x]==["Crow"]


def test_pause_persists_and_panel_does_not_change_epoch():
    e=Engine()
    e.s.arm("Gesture",EFFECTS,1)
    epoch=e.s.epoch
    for state in [False,True,False,True]:
        e.command(("panel",state),None,2)
        assert e.s.tracking_enabled and e.s.epoch==epoch
    e.command(("pause",True),None,3)
    e.command(("panel",False),None,4)
    assert not e.s.tracking_enabled
    e.command(("pause",False),None,5)
    assert e.s.tracking_enabled


def test_short_loss_does_not_rearm():
    g=Gestures()
    for i in range(5):
        assert not g.update([],i*.1,set()).released
    for i in range(10):
        assert not g.update(pair("Crow"),.5+i*.1,set()).released

def test_held_finish_after_missed_fast_motion():
    g=Gestures(True)
    a,b=snap()
    for t in (1,1.1,1.2,1.3):
        assert not g.update(a,t,EFFECTS).name
    assert not g.update([],1.45,EFFECTS).name
    assert not g.update([],1.59,EFFECTS).name
    assert not g.update(b,1.7,EFFECTS).name
    assert g.update(b,1.8,EFFECTS).reason=="held_finish"
    assert not g.update(b,1.9,EFFECTS).name


@pytest.mark.parametrize("hits,false,accepted",[(5,0,True),(4,0,True),(3,0,False),(5,1,False)])
def test_profile_requires_held_out_validation(hits,false,accepted):
    c=Calibration(0)
    for i in range(30):
        fired=i<15 or 20<=i<20+hits or 25<=i<25+false
        r=Result("Particles" if fired else "",features=(.16,.7,.8,5.) if fired else ())
        for n in range(2):
            c.observe(c.start_at+n*.1,r,[point(600,300)])
        assert c.advance(c.end_at+.01)
    assert c.done and bool(c.candidate)==accepted
    if accepted:
        assert c.profile.name=="Personalized"
    assert resolve("Personalized",{"gap":float("nan")}).name=="Meeting"


def test_backoff_and_reconnect_no_visible_frame(monkeypatch):
    e=Engine()
    e.demo_only=False
    e.s.phase,e.s.active="Hidden","Crow"
    e.room=np.zeros((10,10,3),np.uint8)
    attempts=[]
    sent=[]
    def connect():
        attempts.append(now)
        if now<15:
            raise RuntimeError("busy")
        e.output=SimpleNamespace(send=sent.append,close=lambda:None)
    monkeypatch.setattr("app.engine.obs_installed",lambda:True)
    e.connect_output=connect
    e.publishing=True
    e.camera=object()
    for now in range(17):
        e.send_output(e.room,now)
    assert attempts==[0,1,3,7,15] and e.sending
    assert all(x is e.room for x in sent) and e.s.hidden
    e.command(("receiver",True),None,17)
    assert e.health.remote
    e.command(("reconnect",),None,18)
    assert not e.health.remote and e.output is None
    e.send_output(e.room,18)
    assert e.sending


def test_graphics_recovers_and_camera_choice_is_measured():
    h=Health()
    renderer=SimpleNamespace(light=False)
    for i in range(6):
        h.rendered(i,.035,renderer)
    assert renderer.light
    for i in range(60):
        h.rendered(i+6,.015,renderer)
    assert not renderer.light
    assert recommend({"720p":10.1,"480p":16.7})=="480p"
    assert recommend({"720p":28,"480p":30})=="720p"


def test_sideways_snap_separated_only_in_depth():
    g=Gestures(True)
    a=snap()[0][0]
    p=(.17,1.35,.9,.7,.6,.6,.7)
    q=(.72,1.,.61,.7,.34,.6,.7)
    for stamp in (1,1.1,1.2):
        assert not g.update([a],stamp,EFFECTS,depths={id(a):p}).name
    assert g.update([a],1.3,EFFECTS,depths={id(a):q}).name=="Particles"


@pytest.mark.parametrize("kind", ["pinch","turn","wave","stationary","overlap","fist","open"])
def test_meeting_no_accidental_return(kind):
    g=Gestures(True)
    a=snap()[0][0]
    for i in range(6):
        assert not g.update([a],1+i*.065,{"Particles"},True).name
    b=a.copy()
    if kind=="pinch":
        b[4]+=np.array([65.,0])
    if kind=="turn":
        b=(b-b[0])@np.array([[.707,-.707],[.707,.707]])+b[0]
    if kind=="wave":
        b+=np.array([100,0])
    if kind=="fist":
        b[12]=b[4]=b[9]
    if kind=="open":
        b[12]-=[0,70]
    hands=[b,b+[20,0]] if kind=="overlap" else [b]
    for i in range(10):
        assert not g.update(hands,1.39+i*.065,{"Particles"},True).name


def test_probe_never_opens_obs(monkeypatch):
    from app.gesture_check import SnapTrials,ReturnCheck,LocalCheck
    for cls in (lambda:SnapTrials(10),ReturnCheck,LocalCheck):
        e=cls()
        e.demo_only=False
        e.connect_output=lambda:pytest.fail("unexpected camera output")
        e.send_output(None,1)
        assert not e.output and not e.health.sent
