"""Compare live hand observations across Windows panel states. Never broadcast the webcam."""
from collections import Counter
import json
import sys
import time

from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout

from .control import EFFECTS
from .desktop import preferences,singleton
from .engine import Engine
from .profiles import PROFILES
from .widgets import STYLE,Stage,button,label


STATES=("Visible","Minimized","Tray")
SECONDS=11


class BackgroundCheck(Engine):
    compare=True

    def __init__(self):
        super().__init__()
        self.profile=PROFILES["Deliberate"]
        self.log=None
        self.stats={}
        self.last_observed=0
        self.last_camera=0
        self.hold_ms=0

    def send_output(self,final,now):
        # Deliberately ignore everything supplied by the camera/compositor.
        if self.demo and not self.demo_only:
            super().send_output(self.demo[0],now)

    def command(self,args,frame,now):
        if args[0]=="start":
            super().command(args,frame,now)
            self.publishing=True
        elif args[0]=="warm":
            self.room=self.demo[1]
            self.s.arm("Gesture",EFFECTS,now,watch=True)
            self.invalidate()
        elif args[0]=="trial":
            name=args[1]
            self.log=self.stats[name]=Counter()
            self.hold_ms=self.last_observed=self.last_camera=0
            self.s.panel=name!="Tray"
            self.minimized=name=="Minimized"
            self.invalidate()
            self.start_trial=now
            self.sent_start=self.health.sent
            self.stale_start=self.health.stale
        elif args[0]=="end":
            if self.log is not None:
                self.log["duration_ms"]=round(1000*(now-self.start_trial))
                self.log["sent"]=self.health.sent-self.sent_start
                self.log["stale"]=self.health.stale-self.stale_start
                self.log["high_qos"]=int(self.qos.status=="active")
            self.log=None
            self.s.panel=True
            self.minimized=False
            self.invalidate()

    def tracking(self,frame,stamp,now):
        if self.log is not None:
            self.log["cycles"]+=1
            if stamp!=self.last_camera:
                self.log["camera"]+=1
                self.last_camera=stamp
        super().tracking(frame,stamp,now)

    def observe_result(self,when,result,hands):
        c=self.log
        if c is not None:
            c["observations"]+=1
            c["visible_hand"]+=int(bool(hands))
            c["max_latency_ms"]=max(c["max_latency_ms"],self.health.inference_ms)
            if self.last_observed:
                gap=round(1000*(when-self.last_observed))
                c["max_gap_ms"]=max(c["max_gap_ms"],gap)
                c["over_180ms"]+=int(gap>180)
            self.last_observed=when
            if result.reference:
                c["r4_matches"]+=1
            if result.name:
                c["match_"+result.name]+=1
            if result.reason:
                c[result.reason]+=1
            if result.hint.startswith("Lower hands"):
                c["locked"]+=1
            if result.reason in ("ready","contact"):
                self.hold_ms=round(result.progress*500)
                c["max_hold_ms"]=max(c["max_hold_ms"],self.hold_ms)
            if result.reason=="early" or result.reference:
                key="early" if result.reason=="early" else "r4_matches"
                c[f"hold_ms_at_{key}_{c[key]}"]=self.hold_ms
            if not result.contact:
                self.hold_ms=0
        # Score without playing an animation so each stage has equal observation time.
        return True


class Window(QWidget):
    def __init__(self):
        super().__init__(None,Qt.WindowType.Window|Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("PhantomCam · Background comparison")
        self.setObjectName("shell")
        self.setStyleSheet(STYLE)
        self.setFixedSize(650,590)
        box=QVBoxLayout(self)
        self.title=label("Snap · Background comparison","name")
        self.guide=label("You see your local preview. OBS only receives the sample landscape. Three 11-second rounds.")
        self.guide.setWordWrap(True)
        self.guide.setFixedHeight(54)
        self.stage=Stage()
        self.action=button("Start private camera",self.advance,"primary")
        self.action.setEnabled(False)
        self.stop=button("Stop and close",self.close)
        for w in (self.title,self.guide,self.stage,self.action,self.stop):
            box.addWidget(w,int(w is self.stage))
        self.index=-1
        self.finish_at=0.
        self.engine=BackgroundCheck()
        self.engine.start()
        self.tick=QTimer(self)
        self.tick.timeout.connect(self.refresh)
        self.tick.start(50)
        QTimer.singleShot(180000,self.close)

    def advance(self):
        v=self.engine.view
        if self.index<0:
            data=preferences()
            item=next((d for d in v["devices"] if d[0]==data.get("device")),v["devices"][0])
            from .capture import input_mode
            self.engine.capture_mode=input_mode(data,item[1])
            self.engine.post("start",*item)
            self.engine.post("warm")
            self.index=0
            self.action.setEnabled(False)
            return
        self.action.setEnabled(False)
        self.finish_at=time.monotonic()+SECONDS
        self.engine.post("trial",STATES[self.index])
        if self.index==1:
            self.showMinimized()
        elif self.index==2:
            self.hide()
        QTimer.singleShot(SECONDS*1000,self,self.finish)

    def finish(self):
        self.engine.post("end")
        self.index+=1
        self.finish_at=0
        if self.index>=len(STATES):
            self.close()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def refresh(self):
        v=self.engine.view
        if not v:
            return
        if self.finish_at and self.index>0:
            return
        if self.index<0:
            self.action.setEnabled(bool(v["devices"]))
        elif self.index<len(STATES):
            self.title.setText(f"{self.index+1} / 3    {STATES[self.index]}")
            self.guide.setText("RIGHT-HAND SNAPS ONLY. Wait a second. Hold for one second and snap. "
                               "Lower for two seconds. Repeat once, even when the panel disappears.")
            self.action.setText(f"Start {STATES[self.index].lower()} round · 11 seconds" if not self.finish_at
                                else f"Time left · {max(0,int(self.finish_at-time.monotonic())+1)} s")
            self.action.setEnabled(bool(v["ready"] and v["camera"] and v["listening"] and
                                        v["health"]["hand_fps"] and not self.finish_at))
        self.stage.set_frame(v["image"],"PRIVATE",v["camera_status"] or v["hint"],
                             f"{v['camera_fps']} fps","")


def main():
    app=QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    lock=singleton()
    if lock is False:
        print("Quit the PhantomCam tray app first.")
        return 1
    window=Window()
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    window.destroyed.connect(app.quit)
    engine=window.engine
    window.show()
    try:
        app.exec()
    finally:
        engine.quit.set()
        engine.wake.set()
        engine.join()
    print(json.dumps(engine.stats,indent=2),flush=True)
    return 0


if __name__=="__main__":
    sys.exit(main())
