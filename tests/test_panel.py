"""Exercise Qt callbacks offscreen with no device, output or hotkey registration."""
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from app.engine import Engine
from app.ui import Panel
from app.gesture_check import LocalCheck
from app.control import EFFECTS


def test_apply_watch_then_pause_and_practice(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(Engine, "start", lambda e: None)
    monkeypatch.setattr(Engine, "join", lambda e: None)
    panel = Panel(testing=True)
    panel.poll.stop()
    panel.show()
    app.processEvents()
    e = panel.engine
    e.demo_only = False
    e.room = object()
    e.renderer = SimpleNamespace(label="test", problem="")

    def refresh():
        while not e.cmd.empty():
            e.command(e.cmd.get(), object(), 10.)
        e.publish(None, 10., True)
        panel.refresh()

    try:
        refresh()
        panel.modes["Gesture"].click()
        refresh()
        assert panel.watch.isVisible() and panel.watch.isEnabled()
        assert not e.s.listening()
        panel.watch.click()
        refresh()
        assert panel.isVisible() and e.s.listening() == set(EFFECTS)
        assert panel.stage.tag == "GESTURE · LIVE"
        active_epoch=e.s.epoch
        panel.showMinimized()
        app.processEvents()
        refresh()
        assert e.minimized and e.s.listening()==set(EFFECTS)
        panel.hotkey("Panel")
        app.processEvents()
        refresh()
        assert panel.isVisible() and not panel.isMinimized() and not e.minimized
        panel.apply.click()
        refresh()
        assert not e.s.panel and e.s.epoch==active_epoch and e.s.listening()==set(EFFECTS)
        panel.reveal()
        refresh()
        panel.watch.click()
        refresh()
        assert not e.s.listening() and e.s.mode == "Gesture"
        panel.training.click()
        refresh()
        assert panel.stage.tag == "PRACTICE" and not panel.watch.isVisible()
        assert panel.guide.isVisible()
        panel.guide.click()
        refresh()
        assert panel.stage.tag == "PRACTICE · EXIT"
        assert panel.guide.text() == "Stop guide" and e.gesture_effects() == {"Portal"}
        panel.guide.click()
        refresh()
        assert panel.stage.tag == "PRACTICE" and e.gesture_effects() == set(EFFECTS)
        panel.cards["Portal"].title.click()
        assert e.cmd.get_nowait() == ("rehearse", "Portal")
        panel.apply.click()
        refresh()
        assert not e.practice and not panel.guide.isVisible()
        panel.apply.click()
        refresh()
        refresh()
        assert not panel.isVisible() and e.s.paused and not e.s.listening()
        panel.pauseAction.trigger()
        refresh()
        assert e.s.listening()==set(EFFECTS)
    finally:
        panel.shutdown()
        panel.close()


def test_local_probe_skips_virtual_output_and_checks_requested_direction():
    e = LocalCheck()
    e.connect_output()
    assert e.output is None
    for clockwise in (False, True):
        e.command(("trial", "Portal", clockwise), None, 0)
        assert e.gesture_effects() == {"Portal"}
        assert e.gesture_direction() is clockwise
        assert e.practice and e.s.phase == "Live"
