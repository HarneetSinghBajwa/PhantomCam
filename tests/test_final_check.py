"""Exercise the supervised test harness without a webcam or virtual camera."""
import json
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
import app.engine as runtime
from app.control import DURATION, EFFECTS
from app.final_check import FinalRun, FinalWindow, ROUNDS, TIME_LIMIT, summary
from app.renderer import Renderer
from app.sample import sample
from tests.test_pipeline import ReplayHands, perform


@pytest.fixture
def check(monkeypatch):
    e = FinalRun()
    e.demo = sample()
    frame, _, mask = e.demo
    e.demo_only = False
    e.vision = SimpleNamespace(mask=lambda f: mask, eyes=lambda f: [])
    e.renderer = Renderer()
    e.camera = SimpleNamespace(error="", opened=100., fps=10.)
    e.hands = ReplayHands()
    e.last_input = now = 100.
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


def play(step, name):
    perform(step, name)
    step(dt=DURATION[name]+.1)
    perform(step, name, returning=True)
    step(dt=DURATION[name]+.1)


@pytest.mark.parametrize("name", EFFECTS)
def test_full_cycle_is_two_signs(check, name):
    e, step = check
    assert len(ROUNDS) == 20 and ROUNDS.count((name, name)) == 5
    e.post("round", ROUNDS.index((name, name)))
    play(step, name)
    record, = e.records
    assert record["passed"] and record["completed"] == 1
    assert record["Exiting_"+name] == record["Returning_"+name] == 1
    assert record["mixed"] == 1 and not e.output_allowed and record["obs_sent"] == 0
    assert record["exit_recognition_ms"] > 0 and record["return_recognition_ms"] > 0
    assert json.loads(json.dumps(summary(e.records)))["Overall"]["first_pass"] == 1


def test_timeout_and_wrong_sign_survive_retry(check):
    e, step = check
    e.post("round", 4)
    step()
    step(dt=TIME_LIMIT+1)
    e.post("round", 4)
    play(step, "Dove")
    e.post("round", 4)
    play(step, "Crow")
    assert [r["outcome"] for r in e.records] == ["exit timeout", "wrong sign", "passed"]
    s = summary(e.records)["Crow"]
    assert s["wrong"] == 2 and s["first_pass"] == 0 and s["passed"] == 1
    assert s["attempts"] == 3 and s["slots"] == 1


def test_private_window_manual_retry(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(FinalRun, "start", lambda self: None)
    report = tmp_path / "counts.json"
    window = FinalWindow(report)
    window.timer.stop()
    window.opening = 1.
    window.engine.view = dict(ready=True, camera=True, phase="Live", preparing="",
                              camera_fps=10, image=None)
    window.advance()
    assert window.engine.cmd.get_nowait() == ("round", 0)
    window.engine.records.append(dict(effect="Crow", slot=1, attempt=1,
                                      outcome="exit timeout", passed=False))
    window.refresh()
    assert not window.retry.isHidden()
    window.retry.click()
    assert window.engine.cmd.get_nowait() == ("round", 0)
    assert json.loads(report.read_text())["summary"]["Overall"]["timeouts"] == 1
    window.close()
    app.processEvents()
