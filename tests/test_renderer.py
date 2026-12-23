from types import SimpleNamespace
import time
import numpy as np
import cv2
import pytest
from app.renderer import Renderer,cpu
from app.sample import sample
from app.engine import Camera, Engine
from app.control import EFFECTS
from app.scene import Scene
from app.vision import room_moved

@pytest.fixture(scope="module")
def scene():
    return sample()

@pytest.mark.parametrize("name",EFFECTS)
def test_composition_and_fallback(name,scene):
    frame,room,mask=scene
    render=Renderer()
    try:
        src=Scene(name,*scene)
        render.load(src)
        assert np.array_equal(render.render(0),frame)
        assert np.array_equal(render.render(1),room)
        for draw in (render.render,lambda t:cpu(src,t)):
            mid=draw(.4)
            assert mid.dtype==np.uint8 and mid.shape==frame.shape
            assert not np.array_equal(mid,frame)
            assert np.mean(np.abs(mid.astype(float)-room))>1
        assert not render.problem or not render.ctx
    finally:
        render.close()

def test_blank_and_moved_background(scene):
    frame,room,mask=scene
    assert not room_moved(room,frame,mask)
    with pytest.raises(ValueError):
        Scene("Crow",room,room,np.zeros_like(mask))
    rng=np.random.default_rng(100)
    noisy=rng.integers(0,255,size=room.shape,dtype=np.uint8)
    noisy=cv2.GaussianBlur(noisy,(15,15),4)
    assert room_moved(noisy,np.roll(noisy,26,axis=1),np.zeros_like(mask))

class Sink:
    def send(self,frame):
        self.sent=frame.copy()

def test_simulated_meet_and_expiry(scene):
    # No camera access. Force a real renderer through the same loop that owns OBS.
    frame,room,mask=scene
    now=time.monotonic()
    e=Engine()
    e.demo_only=False
    e.renderer=Renderer()
    e.vision=SimpleNamespace(mask=lambda f:mask,eyes=lambda f:[])
    e.camera=SimpleNamespace(latest=(now,frame),opened=now,error="")
    e.room=room
    e.last_input=now
    e.publishing=True  # Simulate explicit Start meeting output.
    e.output=Sink()
    try:
        e.process(now)
        assert np.array_equal(e.output.sent,frame)
        assert np.array_equal(e.view["image"],cv2.flip(frame,1))
        e.post("apply","Manual",{"Particles"})
        e.post("manual","Particles")
        e.process(now)
        assert e.s.phase=="Exiting"
        e.s.start-=4
        e.process(now)
        assert e.s.hidden
        assert np.array_equal(e.output.sent,room)
        e.post("apply","Gesture",{"Particles"})
        e.process(now)
        e.s.deadline=now
        e.process(now)
        assert e.s.hidden and not e.s.listening()
        assert np.array_equal(e.output.sent,room)
        e.post("return")
        e.process(now)
        assert e.s.phase=="Returning"
        e.s.start-=4
        e.process(now)
        assert e.s.phase=="Live" and np.array_equal(e.output.sent,frame)
    finally:
        e.renderer.close()

def test_review_and_practice_never_sent(scene):
    frame,room,mask=scene
    now=time.monotonic()
    e=Engine()
    e.demo_only=False
    e.renderer=SimpleNamespace(label="",problem="",scene=None)
    e.camera=SimpleNamespace(latest=(now,frame),opened=now,error="")
    e.last_input=now
    e.publishing=True  # Simulate explicit Start meeting output.
    e.output=Sink()
    e.review=room
    e.process(now)
    assert np.array_equal(e.output.sent,frame)
    assert np.array_equal(e.view['image'],cv2.flip(room,1))
    e.review=None
    e.room=room
    e.s.phase="Hidden"
    e.s.active="Dove"
    e.practice=True
    e.tracking=lambda *args:None
    e.process(now)
    assert np.array_equal(e.output.sent,room)
    assert np.array_equal(e.view['image'],cv2.flip(frame,1))

def test_portal_collapsed_warp_cannot_repeat_corner(scene):
    frame, room, mask = (a.copy() for a in scene)
    frame[0,0] = (0,0,255)
    mask[0,0] = 1
    original = room.copy()
    result = cpu(Scene("Portal", frame, room, mask), .99)
    assert np.mean(np.abs(result.astype(float)-room)) < 1
    assert np.array_equal(room, original)

def test_black_or_one_fps_capture_does_not_become_ready(scene):
    capture = Camera(0)
    for stamp in range(4):
        capture.accept(np.zeros_like(scene[0]), stamp)
    assert capture.latest is None and "Black" in capture.status
    for stamp in range(5, 8):
        capture.accept(scene[0], stamp)
    assert capture.latest is None and "slow" in capture.status
    capture.accept(scene[0], 7.1)
    assert capture.latest is not None

@pytest.mark.parametrize("frozen", [True, False])
def test_room_capture_needs_distinct_observations(scene, frozen):
    _, room, mask = scene
    e = Engine()
    e.start_cal = 100.
    e.vision = SimpleNamespace(mask=lambda frame: np.zeros_like(mask))
    for tick in range(121):
        now = 100 + tick/30
        e.calibration(room, 100 if frozen else 100+int(tick/3)/10, now)
    assert (e.review is None) == frozen and not e.samples
