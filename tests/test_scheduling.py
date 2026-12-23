from app.background_check import BackgroundCheck
from app.engine import Engine
from app.scheduling import TrackingQoS


def test_active_tracking_sets_and_restores_only_own_execution_speed(monkeypatch):
    calls=[]
    def policy(read,state):
        if read:
            state[1],state[2]=5,5
        else:
            calls.append(tuple(state))
        return True
    e=Engine()
    monkeypatch.setattr(e.qos,"_policy",policy)
    e.camera=object()
    e.sync_tracking_policy()
    assert not calls
    e.s.arm("Gesture",{"Particles"},0)
    e.sync_tracking_policy()
    e.command(("minimized",True),None,1)
    e.sync_tracking_policy()
    e.command(("panel",False),None,2)
    e.sync_tracking_policy()
    assert calls==[(1,5,4)]
    e.command(("pause",True),None,3)
    e.sync_tracking_policy()
    assert calls[-1]==(1,5,5)
    e.command(("pause",False),None,4)
    e.sync_tracking_policy()
    assert e.qos.status=="active"
    e.s.tick(3601)
    e.sync_tracking_policy()
    assert e.qos.status=="default" and calls[-1]==(1,5,5)
    e.practice=True
    e.sync_tracking_policy()
    assert e.qos.status=="active"
    e.camera=None
    e.stop_camera()
    assert e.qos.status=="default"


def test_unavailable_policy_is_optional(monkeypatch):
    q=TrackingQoS()
    calls=[]
    monkeypatch.setattr(q,"_policy",lambda read,state:calls.append(read))
    for i in range(100):
        q.update(True)
    assert calls==[True] and q.status=="unsupported"
    q.update(False)
    assert q.status=="default"


def test_background_diagnostic_never_sends_physical_input(monkeypatch):
    sent=[]
    monkeypatch.setattr(Engine,"send_output",lambda self,frame,now:sent.append(frame))
    e=BackgroundCheck()
    camera,art=object(),object()
    e.send_output(camera,1)
    e.demo=(art,object(),object())
    e.demo_only=False
    for window in ("Visible","Minimized","Tray"):
        e.command(("trial",window),None,2)
        e.send_output(camera,2)
        e.command(("end",),None,3)
    assert sent==[art]*3
