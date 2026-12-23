"""Twenty private live cycles. Save only counters, rates and timings."""
import json
import math
from pathlib import Path
import sys
import time

from PySide6.QtCore import Qt

from . import BUILD
from .control import EFFECTS
from .gesture_check import ReturnCheck, CheckWindow
from .widgets import button

ROUNDS=tuple((effect,effect) for effect in EFFECTS for _ in range(5))
NAMES={"Crow":"Crow","Dove":"Dove","Portal":"Portal","Particles":"Snap"}
GUIDE={
    "Crow":"Both index fingers upright at chest height. Start apart, curl the rest, bring them side by side and hold.",
    "Dove":"Cross your wrists at chest height. Spread all fingers like wings. Hold for a second.",
    "Particles":"Right hand clear of your face. Touch thumb to middle finger until green, then flick once.",
}
TIME_LIMIT=12


def percentile(values):
    return sorted(values)[math.ceil(.95*len(values))-1] if values else None


def rate(stamps):
    if len(stamps)>1 and stamps[-1]>stamps[0]:
        return round((len(stamps)-1)/(stamps[-1]-stamps[0]),2)
    return None


def summary(records):
    result={}
    for name in (*EFFECTS,"Overall"):
        rows=[r for r in records if name=="Overall" or r["effect"]==name]
        if not rows:
            continue
        latency=[r[k] for r in rows for k in ("Exiting_trigger_ms","Returning_trigger_ms") if k in r]
        frames=sum(r.get(p+"_frames",0) for r in rows for p in ("Exiting","Returning"))
        ms=sum(r.get(p+"_ms",0) for r in rows for p in ("Exiting","Returning"))
        ok={r["slot"] for r in rows if r["passed"]}
        first={r["slot"] for r in rows if r["passed"] and r["attempt"]==1}
        result[name]=dict(slots=len({r["slot"] for r in rows}),attempts=len(rows),
            first_pass=len(first),passed=len(ok),wrong=sum(r.get("mismatches",0) for r in rows),
            timeouts=sum(r["outcome"].endswith("timeout") for r in rows),
            stale=sum(r.get("stale",0) for r in rows),trigger_p95_ms=percentile(latency),
            animation_fps=round(1000*frames/ms,2) if ms else None)
    return result


class FinalRun(ReturnCheck):
    mix_all=True
    inspect_crow=True

    def __init__(self):
        super().__init__(ROUNDS)
        self.records=[]
        self.deadline=0
        self.slot=0

    def command(self,args,frame,now):
        if args[0]=="round":
            if self.counts is not None:
                return
            self.slot=args[1]+1
            self.frame_times=[]
            self.hand_times={"Live":[],"Hidden":[]}
            self.ages=[]
            self.frame_ages=[]
            self.capture_rates=[]
            self.draw=[]
            self.deadline=now+TIME_LIMIT
            self.started=now
            self.sign_started=now
            self.cycle_source=dict(self.view.get("health",{}).get("source",{}))
        elif args[0]=="skip" and self.counts is not None:
            self.end("skipped",now)
            return
        super().command(args,frame,now)

    def observe_delivery(self,when,result,age,duplicate):
        if self.counts is None:
            return
        if age>.24:
            self.counts["stale"]+=1
            self.counts["stale_matches"]+=int(bool(result.name))
        elif duplicate:
            self.counts["duplicates"]+=1
        elif self.s.phase in self.hand_times:
            self.ages.append(round(1000*age,1))
            self.hand_times[self.s.phase].append(when)
            self.counts.update(result.checks)

    def observe_result(self,when,result,hands):
        if self.counts is None or self.s.busy:
            return True
        prefix="return" if self.s.hidden else "exit"
        if when>self.deadline:
            return True
        if result.name:
            self.counts[prefix+"_recognition_ms"]=round((when-self.sign_started)*1000)
        if result.hint.startswith("Dove hold"):
            self.counts[prefix+"_dove_hold"]+=1
        if result.trail:
            key=prefix+"_peak_trail"
            self.counts[key]=max(self.counts[key],len(result.trail))
        return False

    def process(self,now):
        before=self.s.phase
        super().process(now)
        c=self.counts
        if c is None:
            return
        if self.last_input and self.last_input>=self.started and (
                not self.frame_times or self.frame_times[-1]<self.last_input):
            self.frame_times.append(self.last_input)
            if getattr(self.camera,"fps",0):
                self.capture_rates.append(self.camera.fps)
        if self.last_input:
            self.frame_ages.append(self.health.age_ms)
        if self.camera_lost or self.s.mode!="Gesture":
            self.end("interrupted",now)
        elif self.s.busy:
            self.draw.append(self.health.draw_ms)
            if self.renderer.light:
                c["light_frames"]+=1
        elif before!=self.s.phase and self.s.hidden:
            self.deadline=now+TIME_LIMIT
            self.sign_started=now
        elif c["completed"]:
            self.end("wrong sign" if c["mismatches"] else "passed",now)
        elif not self.pending and now>self.deadline+.24:
            self.end("return timeout" if self.s.hidden else "exit timeout",now)

    def end(self,outcome,now):
        if self.counts is None:
            return
        c=self.counts
        times=self.frame_times
        data=dict(c,slot=self.slot,effect=ROUNDS[self.slot-1][0],outcome=outcome,
                  attempt=1+sum(r["slot"]==self.slot for r in self.records),
                  passed=outcome=="passed",duration_ms=round((now-self.started)*1000),
                  camera_fps=rate(times),source=self.cycle_source,
                  camera_frames=len(times),frame_age_p95_ms=percentile(self.frame_ages),
                  capture_fps=round(sum(self.capture_rates)/len(self.capture_rates),2) if self.capture_rates else None,
                  renderer=self.renderer.label,
                  camera_gap_ms=max((round((b-a)*1000) for a,b in zip(times,times[1:])),default=None),
                  hand_age_p95_ms=percentile(self.ages),draw_p95_ms=percentile(self.draw),
                  scheduling=self.qos.status,obs_sent=self.health.sent)
        for phase in self.hand_times:
            data[phase+"_tracking_fps"]=rate(self.hand_times[phase])
        for phase in ("Exiting","Returning"):
            if c[phase+"_ms"]:
                data[phase+"_fps"]=round(1000*c[phase+"_frames"]/c[phase+"_ms"],2)
        self.records.append(data)
        self.counts=None
        self.s.reset()
        self.invalidate()

    def publish(self,*args):
        super().publish(*args)
        self.view=dict(self.view,cycle=self.slot,running=self.counts is not None,
                       seconds=max(0,math.ceil(self.deadline-time.monotonic())))


class FinalWindow(CheckWindow):
    def __init__(self,report):
        super().__init__(ROUNDS,FinalRun())
        self.report=report
        self.completed=0
        self.awaiting=False
        self.pending_click=False
        self.retry=button("Repeat missed cycle",self.repeat)
        self.retry.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.layout().itemAt(self.layout().count()-1).layout().insertWidget(1,self.retry)
        self.retry.hide()
        self.heading.setText("20 local cycles   /   5 per effect")
        self.guide.setText("Crow, Dove, Portal, then Snap. Each cycle needs two signs. No OBS or recording.")
        self.action.setShortcut(Qt.Key.Key_Space)
        self.setWindowTitle("PhantomCam · 20 private cycles")

    def repeat(self):
        if self.awaiting and self.step>0:
            self.step-=1
            self.advance()

    def save(self):
        if not self.report:
            return
        records=self.engine.records.copy()
        stats=dict(build=BUILD,profile=self.engine.profile.name,obs_enabled=False,
                   planned=20,summary=summary(records),cycles=records)
        tmp=self.report.with_suffix(".tmp")
        tmp.write_text(json.dumps(stats,indent=2),encoding="utf-8")
        tmp.replace(self.report)

    def advance(self):
        if not self.opening:
            super().advance()
            return
        if self.pending_click or not self.engine.view.get("ready"):
            return
        if not self.confirmed:
            self.confirmed=True
            self.awaiting=True
            self.step=0
        if self.awaiting:
            if self.step==len(self.steps):
                self.close()
                return
            self.retry.hide()
            self.pending_click=True
            self.awaiting=False
            self.action.setEnabled(False)
            self.engine.post("round",self.step)

    def show_round(self,v,now):
        if self.completed<len(self.engine.records):
            self.completed+=1
            self.save()
            self.step+=1
            self.awaiting=True
            self.pending_click=False
            passed=self.engine.records[-1]["passed"]
            self.retry.setVisible(not passed)
            if self.step==len(self.steps) and passed:
                self.close()
                return
        if v.get("running") and v.get("cycle")==self.step+1:
            self.pending_click=False
        self.action.setEnabled(self.awaiting)
        if self.step==len(self.steps):
            self.heading.setText("Last cycle missed")
            self.guide.setText("Repeat the last cycle, or finish with the miss recorded.")
            self.action.setText("Finish")
            return
        self.action.setText("Next cycle   ·   Space" if self.awaiting else "Cycle in progress")
        self.action.setShortcut(Qt.Key.Key_Space)
        if self.pending_click:
            return
        name=self.steps[self.step][0]
        phase=v["phase"]
        hidden=phase=="Hidden"
        sign=NAMES[name]
        busy=phase in ("Exiting","Returning") or v["preparing"]
        action="Next" if self.awaiting else "Lower hands" if busy else "Return" if hidden else "Exit"
        self.heading.setText(f"{self.step+1:02d} / 20     {sign}   {self.step%5+1}/5      ·      {action}")
        guide=GUIDE.get(name)
        if name=="Portal":
            direction="RIGHT, clockwise" if hidden else "LEFT, anticlockwise"
            guide=f"Point with one finger. Start at the top, move {direction}. Finish a full circle in about 2 seconds."
        if busy and not self.awaiting:
            guide="Relax your hands during the animation. Wait for the next prompt."
        self.guide.setText(guide)
        if self.awaiting:
            last=self.engine.records[-1]
            info=f"Last cycle · {last['outcome']}    /    Lower hands, then press Space"
        elif busy:
            info="Lower hands · release before repeating"
        else:
            info=v["hint"] or "Lower hands, then make the sign once"
        self.stage.set_frame(v["image"],"PRIVATE",info,f"{v['camera_fps']} fps","")
        done=sum(r["passed"] for r in self.engine.records)
        status="No OBS or recording" if self.awaiting or busy else f"{v.get('seconds',0)} s left · One sign only"
        self.status.setText(f"{done} of {self.completed} attempts passed    ·    {status}")


def run_final(app):
    report=Path(sys.argv[sys.argv.index("--report")+1]) if "--report" in sys.argv else None
    window=FinalWindow(report)
    window.show()
    try:
        code=app.exec()
    finally:
        window.shutdown()
        window.engine.end("interrupted",time.monotonic())
        window.save()
    if sys.stdout is not None:
        print(json.dumps(summary(window.engine.records)))
    return code
