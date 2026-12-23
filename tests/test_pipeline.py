"""Replay the recognition → engine → renderer → preview/output paths without devices."""
import queue
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import app.engine as runtime
from app.control import DURATION, EFFECTS
from app.gestures import Gestures, Result
from app.renderer import Renderer
from app.sample import sample
from tests.landmarks import pair, snap, trace


class ReplayHands:
    """Run the actual temporal classifier synchronously on supplied landmarks."""
    def __init__(self):
        self.answer = queue.SimpleQueue()
        self.epoch = None
        self.observed = []

    def submit(self, frame, epoch, enabled, hidden, stamp, prearmed=False):
        if self.epoch != epoch:
            self.g = Gestures(prearmed,self.profile)
            self.epoch = epoch
        r = self.g.update(self.observed, stamp, enabled, hidden)
        self.answer.put((epoch, stamp, r, self.observed, None))


class Monitor:
    def send(self, image):
        self.sent = image.copy()


@pytest.fixture(scope="module")
def demo():
    return sample()


@pytest.fixture
def rig(demo, monkeypatch):
    frame, room, mask = demo
    e = runtime.Engine()
    e.demo = demo
    e.demo_only = False
    e.publishing = True  # Simulate explicit Start meeting output.
    e.output = Monitor()
    e.room = room
    e.renderer = Renderer()
    e.vision = SimpleNamespace(mask=lambda f: mask, eyes=lambda f: [])
    e.camera = SimpleNamespace(error="", opened=100.)
    e.hands = ReplayHands()
    e.last_input = 100.
    now = 100.
    monkeypatch.setattr(runtime, "time", SimpleNamespace(monotonic=lambda: now))

    def step(hands=(), dt=.1):
        nonlocal now
        now += dt
        e.camera.latest = (now, frame)
        e.hands.observed = hands
        e.process(now)

    try:
        yield e, step
    finally:
        e.renderer.close()


@pytest.mark.parametrize("interruption", ["stalled", "camera_lost"])
def test_meet_confirmation_expires_on_interruption(rig, interruption):
    e, step = rig
    e.camera.quit = SimpleNamespace(set=lambda: None)
    e.s.phase, e.s.active = "Hidden", "Crow"
    step()
    e.command(("receiver", True), None, 100.1)
    assert e.health.remote
    e.process(100.5 if interruption == "stalled" else 102.)
    assert getattr(e, interruption) and e.sending
    assert np.array_equal(e.output.sent, e.room)
    assert not e.health.remote
    e.command(("receiver", True), None, 102.)
    assert not e.health.remote
    step(dt=2.1)
    assert e.s.hidden and not e.health.remote
    e.command(("receiver", True), None, 102.2)
    assert e.health.remote


def perform(step, name, returning=False):
    for _ in range(8):
        step()
    if name == "Portal":
        for _, hands in trace("sparse", returning):
            step(hands)
    elif name == "Particles":
        for hands in [snap()[0],*snap()]:
            step(hands)
    else:
        for _ in range(7):
            step(pair(name))


@pytest.mark.parametrize("name", EFFECTS)
def test_visible_live_gestures_reach_output_in_both_directions(rig, demo, name):
    e, step = rig
    frame, room, _ = demo
    e.post("apply", "Gesture", [name], True)
    perform(step, name)
    assert e.s.phase == "Exiting" and e.s.active == name
    step(dt=DURATION[name]*.4)
    assert not np.array_equal(e.output.sent, frame)
    assert not np.array_equal(e.output.sent, room)
    assert np.array_equal(e.view["image"], cv2.flip(e.output.sent, 1))
    step(dt=DURATION[name])
    assert e.s.hidden and np.array_equal(e.output.sent, room)
    perform(step, name, returning=True)
    assert e.s.phase == "Returning"
    step(dt=DURATION[name])
    assert e.s.phase == "Live" and np.array_equal(e.output.sent, frame)


@pytest.mark.parametrize("name", EFFECTS)
@pytest.mark.parametrize("hidden", [False, True])
def test_practice_renders_only_in_preview(rig, demo, name, hidden):
    e, step = rig
    frame, room, _ = demo
    if hidden:
        e.s.phase, e.s.active = "Hidden", "Crow"
    else:
        e.room = None  # use sample backdrop before calibration
    e.post("practice")
    perform(step, name)
    assert e.view["rehearsal"] == name
    step(dt=DURATION[name]*.18)
    assert not np.array_equal(e.view["image"], cv2.flip(frame, 1))
    assert not np.array_equal(e.view["image"], cv2.flip(room, 1))
    assert np.array_equal(e.output.sent, room if hidden else frame)
    step(dt=6.)
    assert not e.view["rehearsal"] and e.s.hidden == hidden
    assert e.renderer.scene is None and e.practice


def test_live_portal_direction_and_explicit_pause(rig, demo):
    e, step = rig
    e.post("apply", "Gesture", EFFECTS, True)
    perform(step, "Portal", returning=True)
    assert e.s.phase == "Live" and "Wrong" in e.hint
    assert np.array_equal(e.output.sent, demo[0])
    e.post("panel", False)
    step()
    assert e.s.listening() and e.view["image"] is None
    e.post("panel", True)
    step()
    assert e.s.listening()
    e.post("pause",True)
    perform(step, "Portal")
    assert not e.s.listening() and e.s.paused and not e.s.busy


def test_cancel_rehearsal_and_reject_stale_match(rig, demo):
    e, step = rig
    e.post("practice")
    e.post("rehearse", "Portal")
    step()
    assert e.view["rehearsal"] == "Portal"
    old_epoch = e.s.epoch
    e.post("cancel")
    e.post("apply", "Gesture", EFFECTS, True)
    e.hands.answer.put((old_epoch, 100.1, Result("Dove"), [], None))
    step()
    e.hands.answer.put((e.s.epoch, 99., Result("Crow"), [], None))
    step()
    assert not e.practice and e.rehearsal is None and e.renderer.scene is None
    assert e.s.phase == "Live" and np.array_equal(e.output.sent, demo[0])


def test_manual_watch_and_reset(rig, demo):
    e, step = rig
    e.post("apply", "Manual", ["Portal"], True)
    e.post("manual", "Portal")
    step()
    assert e.s.busy and not e.s.listening()
    e.post("reset")
    step()
    assert not e.s.watching and np.array_equal(e.output.sent, demo[0])


def test_main_guide_cycles_directions_without_publishing(rig, demo):
    e, step = rig
    frame, room, _ = demo
    e.room = None
    e.post("practice")
    e.post("portal_guide")
    step()
    for clockwise in (False, True):
        assert e.view["guide_clockwise"] is clockwise
        assert e.gesture_effects() == {"Portal"}
        assert np.array_equal(e.view["image"][150, 675 if clockwise else 605], [142,249,182])
        assert np.array_equal(e.output.sent, frame)
        perform(step, "Portal", not clockwise)
        assert e.rehearsal is None and e.guide_clockwise is clockwise
        perform(step, "Portal", clockwise)
        assert e.rehearsal and e.rehearsal.returning is clockwise
        step(dt=.45)
        assert e.s.phase == "Live" and np.array_equal(e.output.sent, frame)
        step(dt=6.)
        assert e.guide_clockwise is not clockwise
    e.post("cancel")
    step()
    assert not e.practice and e.guide_clockwise is None
    assert np.array_equal(e.view["image"], cv2.flip(frame, 1))


def test_watch_guide_only_on_private_side(rig, demo):
    e, step = rig
    e.post("apply", "Gesture", ["Portal"], True)
    for _ in range(8):
        step()
    assert np.array_equal(e.view["image"], cv2.flip(demo[0], 1))
    for _, hands in trace("sparse"):
        step(hands)
        if not e.s.busy:
            assert np.array_equal(e.view["image"][150, 605], [142,249,182])
            assert np.array_equal(e.output.sent, demo[0])
    step(dt=4.)
    assert e.s.hidden and np.array_equal(e.view["image"][150, 675], [142,249,182])
    assert np.array_equal(e.output.sent, demo[1])


@pytest.mark.parametrize("hidden",[True,False])
@pytest.mark.parametrize("display",["visible","minimized","tray"])
def test_deliberate_snap_overlay_and_commit(rig,demo,hidden,display):
    from app.profiles import lab_profile
    from tests.test_deliberate import CONTACT,FLICK,LOADED,FOLDED,FACE
    e,step=rig
    class LabHands(ReplayHands):
        def submit(self,frame,epoch,enabled,hidden,stamp,prearmed=False):
            if self.epoch!=epoch:
                self.g=Gestures(prearmed,self.profile)
                self.epoch=epoch
            a=self.observed[0] if self.observed else None
            r=self.g.update(self.observed,stamp,enabled,hidden,rights={id(a):.98},face=FACE,
                            depths={id(a):FOLDED if a is FLICK else LOADED})
            self.answer.put((epoch,stamp,r,self.observed,None))
    e.hands=LabHands()
    e.profile=lab_profile({})
    if hidden:
        e.s.phase,e.s.active="Hidden","Crow"
    e.post("apply","Gesture",EFFECTS,True)
    for _ in range(8):
        step()
    for i in range(12):
        if i==3 and display!="visible":
            # Move the window halfway through arming. Do not lose contact.
            e.post("minimized",True) if display=="minimized" else e.post("panel",False)
        step([CONTACT])
        assert e.s.hidden==hidden and not e.s.busy
        assert np.array_equal(e.output.sent,demo[int(hidden)])
        if i>=3 and display!="visible":
            assert e.view["image"] is None and e.s.listening()
        else:
            assert not np.array_equal(e.view["image"],cv2.flip(e.output.sent,1))
        assert (e.snap_progress==1.)==(i>=5)
    step([FLICK])
    assert e.s.phase==("Returning" if hidden else "Exiting")
    assert e.s.active==("Crow" if hidden else "Particles")


def test_hiding_during_guided_effect_clears_private_state(rig, demo):
    e, step = rig
    e.post("practice")
    e.post("portal_guide")
    perform(step, "Portal")
    assert e.rehearsal
    e.post("panel", False)
    step()
    assert e.view["image"] is None and e.rehearsal is None
    assert e.guide_clockwise is None and np.array_equal(e.output.sent, demo[0])


@pytest.mark.parametrize("watch", [True, False])
@pytest.mark.parametrize("return_sign", ["Crow", "Particles"])
def test_crow_release_during_animation_then_immediate_return(rig, watch, return_sign):
    e, step = rig
    e.post("apply", "Gesture", ["Crow"], watch)
    if not watch:
        e.post("panel", False)
    perform(step, "Crow")
    assert e.s.phase == "Exiting"
    for _ in range(43):
        step()  # release happened while the flock was still flying
    for _ in range(5):
        step(pair("Crow") if return_sign=="Crow" else snap()[0])
    assert e.s.hidden
    if return_sign == "Crow":
        for _ in range(7):
            step(pair("Crow"))
    else:
        for hands in [snap()[0],*snap()]:
            step(hands)
    assert e.s.phase == "Returning"
    assert e.s.active == e.renderer.scene.name == "Crow"
    for _ in range(52):
        step()
    assert e.s.phase == "Live"
    perform(step, "Crow")
    assert e.s.phase == "Exiting"


def test_holding_crow_cannot_undo_exit(rig, demo):
    e, step = rig
    e.post("apply", "Gesture", EFFECTS, True)
    perform(step, "Crow")
    for _ in range(62):
        step(pair("Crow"))
    assert e.s.hidden and np.array_equal(e.output.sent, demo[1])


class Delayed:
    def submit(self, fn, *args):
        from concurrent.futures import Future
        self.fn, self.args, self.job = fn, args, Future()
        self.job.set_running_or_notify_cancel()
        return self.job

    def complete(self):
        self.job.set_result(self.fn(*self.args))


@pytest.mark.parametrize("cancel", [False,True])
def test_background_build_keeps_hidden_feed_and_obeys_reset(rig,demo,cancel):
    e,step=rig
    e.executor=Delayed()
    e.s.phase,e.s.active="Hidden","Crow"
    e.post("apply","Gesture",["Crow"],True)
    perform(step,"Particles")
    assert e.view["preparing"]=="Crow"
    for _ in range(3):
        step()
        assert e.s.hidden and np.array_equal(e.output.sent,demo[1])
    if cancel:
        e.post("reset")
    e.executor.complete()
    step()
    assert not e.pending
    if cancel:
        assert e.s.phase=="Live" and np.array_equal(e.output.sent,demo[0])
    else:
        assert e.s.phase=="Returning" and e.s.active=="Crow"


def test_expiry_cancels_inflight_gesture(rig,demo):
    e,step=rig
    e.executor=Delayed()
    e.s.phase,e.s.active="Hidden","Portal"
    e.post("apply","Gesture",["Portal"],True)
    perform(step,"Particles")
    e.s.deadline=0
    e.executor.complete()
    step()
    assert not e.pending and e.s.hidden and e.s.mode=="Normal"
    assert np.array_equal(e.output.sent,demo[1])


@pytest.mark.parametrize("name", EFFECTS)
def test_twenty_cycles_for_each_effect(rig, demo, monkeypatch, name):
    e,step=rig
    # Test state and classification over long sequences without doing hundreds
    # of full shader compilations. Dedicated short cases cover real pixels.
    monkeypatch.setattr(runtime,"build_scene",lambda *args:SimpleNamespace(name=args[1],frame=demo[0]))
    monkeypatch.setattr(e.renderer,"load",lambda s:setattr(e.renderer,"scene",s))
    monkeypatch.setattr(e.renderer,"render",lambda p:demo[0])
    e.output.send=lambda image:None
    e.post("apply","Gesture",EFFECTS,False)
    e.post("panel",False)
    for cycle in range(20):
        perform(step,name)
        assert e.s.phase=="Exiting" and e.s.active==name
        step(dt=6)
        assert e.s.hidden
        perform(step,"Particles" if cycle%2 else name,True)
        assert e.s.phase=="Returning" and e.s.active==name
        step(dt=6)
        assert e.s.phase=="Live"
