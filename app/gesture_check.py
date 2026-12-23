"""Optional, guided local test. No virtual camera, hotkeys or camera recording."""
from collections import Counter
import json
from pathlib import Path
import sys
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget, QVBoxLayout

from .desktop import preferences
from .engine import Engine
from .profiles import resolve, lab_profile
from .control import EFFECTS
from .widgets import STYLE, Stage, button, label, row


STEPS = (
    ("Portal", "Point one index finger. Draw a big circle back to the green dot, either way."),
    ("Crow", "Start apart at your chest. Bring upright index fingers side by side. Curl the rest and hold."),
    ("Dove", "Cross your wrists near your chest. Spread all fingers like wings and hold."),
    ("Particles", "Touch thumb to middle finger, then snap the middle finger toward your palm."),
)
PORTALS = (
    ("Portal", "One index finger. Start at the top, move LEFT, down, right, back up. Take 2 seconds."),
    ("Portal", "Now start at the top, move RIGHT, down, left, back up. Follow your mirrored view."),
)
ROUNDS = (("Particles","Particles"), ("Crow","Crow"), ("Dove","Dove"), ("Portal","Portal"),
          ("Particles","Particles"), ("Crow","Particles"), ("Dove","Particles"), ("Portal","Particles"))
FOCUS = (("Crow","Crow"),("Crow","Particles"),("Particles","Particles"))
COMBINED = (("Crow","Crow"),("Crow","Particles"),("Dove","Dove"),
            ("Particles","Particles"),("Crow","Particles"))
SCREEN = (
    ("Right chest · snap", True),
    ("Right shoulder · snap", True),
    ("Turn your right hand sideways · snap", True),
    ("Middle of chest · right-hand snap", True),
    ("Lean left · right-hand snap", True),
    ("Rub your nose with your right hand", False),
    ("Scratch your right cheek", False),
    ("Rest your chin on your hand, then withdraw", False),
    ("Hold the pinch and tilt your wrist", False),
    ("Flick immediately, before green", False),
)


class LocalCheck(Engine):
    output_allowed=False
    def __init__(self):
        super().__init__()
        self.counts = Counter()
        self.target = ""
        self.results = []

    def connect_output(self):
        # Deliberately do not construct a virtual camera writer, even if installed.
        pass

    def command(self, args, frame, now):
        if args[0] == "trial":
            self.target, self.guide_clockwise = args[1:]
            self.counts = Counter()
            self.results.append((f"{len(self.results)+1}. {self.target}", self.counts))
            self.practice = True
            self.invalidate()
        elif args[0] == "start":
            super().command(args, frame, now)

    def tracking(self, frame, stamp, now):
        previous = self.last_result
        playing = self.rehearsal is not None
        super().tracking(frame, stamp, now)
        if not self.target:
            return
        log = self.counts
        if self.rehearsal:
            if not playing:
                log[self.rehearsal.name] += 1
                if self.rehearsal.name == "Portal":
                    log["clockwise" if self.rehearsal.returning else "anticlockwise"] += 1
            log["playback_ticks"] += 1
        elif self.last_result and self.last_result != previous:
            log["results"] += 1
            log[f"hands_{len(self.landmarks)}"] += 1
            log["longest_trail"] = max(log["longest_trail"], len(self.trail))
            for prefix, field in (("Lower hands", "unarmed"), ("Contact", "contact"),
                                  ("Crow hold", "crow_pose"), ("Dove hold", "dove_pose"),
                                  ("Trace", "drawing"), ("Close the circle", "near_closure"),
                                  ("Wrong way", "wrong_way_hint"),
                                  ("Clockwise", "clockwise_arc"), ("Anticlockwise", "anticlockwise_arc"),
                                  ("Keep pointing", "point_gap"), ("Lost", "lost_point")):
                if self.hint.startswith(prefix):
                    log[field] += 1
            if previous:
                gap = round((self.last_result - previous) * 1000)
                log["max_gap_ms"] = max(log["max_gap_ms"], gap)


class ReturnCheck(Engine):
    """Exercise the live session, including hidden frames, without opening OBS."""
    output_allowed=False
    mix_all=False
    def __init__(self, rounds=ROUNDS):
        super().__init__()
        self.rounds=rounds
        self.results=[]
        self.counts=None
        self.previous_tick=0.
        self.phase="Live"
        self.since=0.

    def connect_output(self):
        pass

    def command(self,args,frame,now):
        if args[0]=="round":
            self.round_index=args[1]
            self.invalidate()
            self.s.reset()
            self.room=self.demo[1]
            name,back=self.rounds[args[1]]
            mixed=self.mix_all or self.rounds is COMBINED or args[1]>=4 or (self.rounds is FOCUS and args[1]>0)
            self.s.snap_return=mixed
            self.s.arm("Gesture", EFFECTS if mixed else {name}, now, watch=True)
            self.counts=Counter()
            self.counts["requested_exit_"+name]=1
            self.counts["requested_return_"+back]=1
            self.counts["mixed"]=int(mixed)
            if getattr(self.camera,"input_size",None):
                w,h=self.camera.input_size
                self.counts[f"input_{w}x{h}_{self.camera.input_format}"]=1
            self.results.append((str(args[1]+1),self.counts))
            self.phase="Live"
            self.previous_tick=self.since=now
        elif args[0]=="start":
            super().command(args,frame,now)

    def process(self,now):
        previous=self.last_result
        super().process(now)
        log=self.counts
        if log is None:
            return
        prefix="hidden_" if self.s.hidden else "live_"
        dt=round(1000*(now-self.previous_tick))
        self.previous_tick=now
        log["max_tick_ms"]=max(dt,log["max_tick_ms"])
        if self.phase!=self.s.phase:
            log[self.phase+"_ms"]=round(1000*(now-self.since))
            self.since=now
            self.phase=self.s.phase
            if self.s.busy:
                log[self.phase+"_"+self.last_trigger]+=1
                log[self.phase+"_animation_"+self.s.active]+=1
                if self.health.latencies:
                    log[self.phase+"_trigger_ms"]=self.health.latencies[-1]
                desired=self.rounds[self.round_index][int(self.phase=="Returning")]
                if self.last_trigger!=desired:
                    log["mismatches"]+=1
            elif self.s.phase=="Live":
                log["completed"]+=1
        if self.s.busy:
            log[self.phase+"_frames"]+=1
            if self.release_ready:
                log[self.phase+"_released"]=1
        elif self.last_result and self.last_result!=previous:
            if self.last_reason:
                log[prefix+"observations_"+self.last_reason]+=1
            log[prefix+"samples"]+=1
            log[prefix+"hands_"+str(len(self.landmarks))]+=1
            if self.contact:
                log[prefix+"contact"]+=1
            if self.hint.startswith("Snap ready"):
                log[prefix+"loaded"]+=1
            if self.hint.startswith("Lower"):
                log[prefix+"locked"]+=1
            if self.hint.startswith("Crow hold"):
                log[prefix+"crow_hold"]+=1


class SnapTrials(Engine):
    """One attempt per timed prompt. A recognized attempt cannot count twice."""
    output_allowed=False
    def __init__(self,total,manual=False,screen=False):
        super().__init__()
        self.compare=screen
        self.manual=manual or screen
        self.cue_started=False
        self.waiting=False
        self.total=total
        self.results=[]
        self.trial_start=None
        self.slot=0
        self.finished=False

    def command(self,args,frame,now):
        if args[0]=="trials":
            self.practice=True
            self.trial_start=now
            self.waiting=self.manual
            self.invalidate()
        elif args[0]=="attempt" and self.waiting:
            if self.slot>=self.total:
                self.finished=True
                return
            self.slot+=1
            self.elapsed=0.
            self.trial_start=now
            self.waiting=False
            self.cue_started=False
            self.results.append((str(self.slot),Counter(matched=0)))
            self.invalidate()
        elif args[0]=="start":
            super().command(args,frame,now)

    def gesture_effects(self):
        return {"Particles"}

    def observe_result(self,when,result,hands):
        # Label by camera capture time, even if several results arrive at once.
        start=self.trial_start+(0 if self.manual else (self.slot-1)*3.5)
        if not start+1.1<=when<start+(6.1 if self.manual else 3.5):
            return True
        counts=self.results[-1][1]
        counts["samples"]+=1
        if hands:
            counts["visible"]+=1
            counts["two_visible"]+=int(len(hands)>1)
        if result.hint.startswith("Lower hands"):
            counts["unarmed"]+=1
        if result.reason:
            counts[result.reason]+=1
        if result.reference:
            counts["r4_"+result.reference]+=1
        if result.name=="Particles":
            if counts["matched"]:
                counts["extra"]+=1
            else:
                counts["matched"]=1
                counts["response_ms"]=round(1000*(when-start-1.1))
        return True

    def tracking(self,frame,stamp,now):
        if self.trial_start is None:
            return
        if self.manual and self.waiting:
            return
        elapsed=now-self.trial_start
        # Leave 240 ms for the last in-window capture to reach the engine.
        if self.manual and (elapsed>=6.34 or (not self.compare and self.results[-1][1]["matched"] and
                elapsed>1.85+self.results[-1][1]["response_ms"]/1000)):
            if self.compare:
                c=self.results[-1][1]
                expected=SCREEN[self.slot-1][1]
                c["complete"]=1
                c["expected"]=int(expected)
                c["unobserved"]=int(c["visible"]<2)
                c["correct"]=int(not c["unobserved"] and not c["extra"] and c["matched"]==expected)
                c["false_activation"]=int(not expected and c["matched"])
                c["missed"]=int(expected and not c["matched"])
            self.waiting=True
            self.finished=self.slot>=self.total
            self.invalidate()
            return
        slot=self.slot if self.manual else 1+int(max(0,elapsed-.24)/3.5)
        if slot>self.total:
            self.finished=True
            return
        self.elapsed=elapsed if self.manual else elapsed-(slot-1)*3.5
        if self.slot!=slot:
            self.slot=slot
            self.results.append((str(slot),Counter(matched=0)))
            self.cue_started=False
            self.invalidate()
        if self.compare and not self.cue_started and stamp>=self.trial_start+1.1:
            # No contact from the countdown can contribute to a scored trial.
            self.invalidate()
            self.prearmed=True
            self.cue_started=True
        super().tracking(frame,stamp,now)
        counts=self.results[-1][1]
        if counts["matched"]:
            self.hint=("Unexpected snap · lower hand" if self.compare and not SCREEN[self.slot-1][1]
                       else "Snap recognized · lower hand")

    def publish(self,*args):
        super().publish(*args)
        key="correct" if self.compare else "matched"
        self.view=dict(self.view,slot=self.slot,elapsed=getattr(self,"elapsed",0),waiting=self.waiting,
                       finished=self.finished,score=sum(c[key] for _,c in self.results))


class CrowTrials(SnapTrials):
    """One scored motion per cue. Use the real tracking path without playback."""
    inspect_crow=True

    def __init__(self):
        super().__init__(5,manual=True)
        self.last_pose=self.pose_start=None

    def gesture_effects(self):
        return set(EFFECTS) if self.slot in (3,4) else {"Crow"}

    def observe_delivery(self,when,result,age,duplicate):
        if not self.trial_start+1.1<=when<self.trial_start+6.1:
            return
        counts=self.results[-1][1]
        counts["max_age_ms"]=max(counts["max_age_ms"],round(age*1000))
        if age>.24:
            counts["stale"]+=1
            counts["stale_crow"]+=int(result.name=="Crow")
        elif duplicate:
            counts["duplicate_input"]+=1

    def observe_result(self,when,result,hands):
        t=when-self.trial_start
        if not 1.1<=t<6.1:
            return True
        c=self.results[-1][1]
        c["samples"]+=1
        c.update(result.checks)
        c["hands_"+str(len(hands))]+=1
        if result.hint.startswith("Crow hold") or result.name=="Crow":
            if self.last_pose is None or when-self.last_pose>.24:
                self.pose_start=when
            self.last_pose=when
            c["longest_hold_ms"]=max(c["longest_hold_ms"],round((when-self.pose_start)*1000))
        if result.name:
            if c["matched"] or c["wrong"]:
                c["extra"]+=1
            else:
                c["matched" if result.name=="Crow" else "wrong"]=1
                c["trigger_"+result.name]=1
                c["response_ms"]=round((t-1.1)*1000)
        return True

    def tracking(self,frame,stamp,now):
        if self.waiting or not self.slot:
            return
        self.elapsed=now-self.trial_start
        c=self.results[-1][1]
        if self.elapsed>=6.34 or ("response_ms" in c and self.elapsed>=1.85+c["response_ms"]/1000):
            c["complete"]=1
            c["timeout"]=int("response_ms" not in c)
            self.waiting=True
            self.finished=self.slot>=self.total
            self.invalidate()
            return
        if not self.cue_started and stamp>=self.trial_start+1.1:
            self.invalidate()
            self.prearmed=True
            self.cue_started=True
            self.last_pose=self.pose_start=None
        Engine.tracking(self,frame,stamp,now)
        if c["matched"] or c["wrong"]:
            self.hint="Crow detected · lower hands" if c["matched"] else "Other sign · lower hands"


class CheckWindow(QWidget):
    def __init__(self, steps=STEPS, engine=None):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.steps = steps
        self.setWindowTitle("PhantomCam · Local gesture check")
        self.setObjectName("shell")
        self.setStyleSheet(STYLE)
        self.setFixedSize(648, 570)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        self.heading = label("Local gesture check", "name")
        self.guide = label(f"{len(steps)} rounds. Lower hands between signs. No OBS or recording.")
        self.guide.setWordWrap(True)
        self.guide.setFixedHeight(35)
        self.stage = Stage()
        self.status = label("Only recognition counts and timing are reported. Start when ready.")
        self.status.setWordWrap(True)
        self.status.setFixedHeight(36)
        for widget in (self.heading, self.guide, self.stage, self.status):
            layout.addWidget(widget, 1 if widget is self.stage else 0)
        controls = row()
        self.action = button("Start local check", self.advance, "primary")
        self.action.setEnabled(False)
        self.confirmed = False
        controls.addWidget(self.action)
        stop=button("Stop and close", self.close)
        # Do not let Space activate Stop when Ready temporarily loses focus.
        stop.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        stop.setShortcut(Qt.Key.Key_Escape)
        controls.addWidget(stop)
        layout.addLayout(controls)
        self.engine = engine or (CrowTrials() if "--crow-screen" in sys.argv else
                       SnapTrials(len(steps),"--self-paced" in sys.argv,"--snap-screen" in sys.argv) if isinstance(steps,range) else
                       ReturnCheck(steps) if steps in (ROUNDS, FOCUS, COMBINED) else LocalCheck())
        self.step = -1
        self.opening = self.since = 0
        self.matched = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.engine.start()
        self.timer.start(33)

    def advance(self):
        v = self.engine.view
        if not self.opening:
            data=preferences()
            index = data.get("device")
            device = next((d for d in v["devices"] if d[0] == index), v["devices"][0])
            self.engine.profile=lab_profile(data)
            if self.engine.compare:
                self.engine.profile=resolve("Deliberate")
            elif "--profile" in sys.argv:
                self.engine.profile=resolve(sys.argv[sys.argv.index("--profile")+1],data.get("personal"))
            from .capture import input_mode,MODES
            self.engine.capture_mode=input_mode(data,device[1])
            if "--input-mode" in sys.argv:
                mode=sys.argv[sys.argv.index("--input-mode")+1]
                if mode in MODES:
                    self.engine.capture_mode=mode
            self.engine.post("start", *device)
            self.opening = time.monotonic()
            self.action.setEnabled(False)
            self.status.setText("Opening your webcam locally…")
            return
        if not v["camera"] or not v["ready"]:
            return
        if self.confirmed and isinstance(self.engine,SnapTrials):
            self.engine.post("attempt")
            return
        self.confirmed = True
        if isinstance(self.engine,SnapTrials):
            self.engine.post("trials")
            self.action.setVisible(self.engine.manual)
            self.action.setShortcut(Qt.Key.Key_Space)
            return
        self.step += 1
        if self.step == len(self.steps):
            self.timer.stop()
            self.close()
            return
        if isinstance(self.engine,ReturnCheck):
            self.engine.post("round", self.step)
            self.since=time.monotonic()
            self.phase=""
            self.action.setText("Skip round")
            return
        name, instruction = self.steps[self.step]
        self.heading.setText(f"{self.step+1} / {len(self.steps)}     {name}")
        self.guide.setText(instruction)
        self.engine.post("trial", name, bool(self.step) if self.steps is PORTALS else None)
        self.since = time.monotonic()
        self.matched = False
        self.status.setText("Lower hands until Ready, then try the sign.")
        self.action.setEnabled(True)
        self.action.setText("Skip this sign")

    def refresh(self):
        v = self.engine.view
        now = time.monotonic()
        while not self.engine.events.empty():
            kind, message = self.engine.events.get()
            if kind == "warning":
                self.status.setText(message)
                if self.opening and not v.get("camera"):
                    self.timer.stop()
                    QTimer.singleShot(3500, self.close)
                    return
        if not v:
            return
        if not self.opening:
            self.action.setEnabled(bool(v["devices"]))
            self.stage.set_frame(v["image"], "SAMPLE", "Camera off", "", "")
            if not v["devices"]:
                self.status.setText("No physical camera detected. Close and retry after reconnecting.")
            return
        if not v["camera"] or not v["ready"]:
            self.action.setEnabled(False)
            self.status.setText(v["camera_status"] or "Waiting for fresh video…")
            if self.step >= 0:
                self.since = now
            if not v["camera"] and now - self.opening > 10:
                self.close()
            return
        self.action.setEnabled(True)
        if not self.confirmed:
            self.stage.set_frame(v["image"], "LOCAL ONLY", "Check that you can see yourself", f"{v['camera_fps']} fps", "")
            self.guide.setText("Confirm your picture before starting. Lower hands between signs.")
            self.status.setText("No video in the preview? Stop and close, then check other camera apps.")
            self.action.setText("I can see myself · start signs")
            return
        if isinstance(self.engine,SnapTrials):
            if v.get("finished"):
                self.timer.stop()
                self.close()
                return
            if isinstance(self.engine,CrowTrials):
                if "waiting" not in v:
                    return
                waiting=v["waiting"]
                i=v["slot"]+int(waiting)
                t=v["elapsed"]
                phase="READY" if waiting else "LOWER HANDS" if t<1.1 else "CROW ONCE"
                self.heading.setText(f"{i} / 5    ·    {phase}")
                self.guide.setText("Raise both hands. Leave a small gap between upright index tips." if i==5 else
                                   "Show both upright index fingers apart at chest height, other fingers folded. Bring them together steadily and hold.")
                self.action.setEnabled(waiting)
                self.action.setText("Start round  ·  Space" if waiting else "One attempt only")
                remaining="" if waiting else f"   ·   {max(0.,6.1-t):.1f} s"
                self.status.setText(f"{v['score']} detected{remaining}    ·    Hold still for 2 seconds. No OBS or recording.")
                info="Lower hands, press Space, then wait for CROW ONCE" if waiting else "Lower hands" if t<1.1 else v["hint"] or "Hold Crow"
                self.stage.set_frame(v["image"],"LOCAL ONLY",info,f"{v['camera_fps']} fps","")
                return
            if self.engine.compare:
                slot=v["slot"]
                waiting=v["waiting"]
                i=slot if waiting else slot-1
                if i<0 or i>=len(SCREEN):
                    return
                task,positive=SCREEN[i]
                t=v["elapsed"]
                phase="READY" if waiting else "LOWER HAND" if t<1.1 else "SNAP" if positive else "NO SNAP" if i<9 else "EARLY FLICK"
                self.heading.setText(f"{i+1} / 10     {phase}     ·     Deliberate")
                self.guide.setText(task+"\n"+("Hold for half a second until green, then snap once."
                                   if positive else "This should not trigger an effect."))
                self.action.setEnabled(waiting)
                self.action.setText("Start round  ·  Space" if waiting else "Round in progress")
                info=("Lower your hand, then press Space" if waiting else "Lower hand" if t<1.1
                      else v["hint"] or task)
                self.stage.set_frame(v["image"],"LOCAL ONLY",info,f"{v['camera_fps']} fps","")
                time_left="" if waiting else f"   ·   {max(0.,6.1-t):.1f} s left"
                self.status.setText(f"{v['score']} correct{time_left}   ·   No OBS or recording")
                return
            if self.engine.manual:
                self.action.setEnabled(v.get("waiting",False))
                self.action.setText("Ready for next snap  ·  Space" if v.get("waiting") else "Attempt in progress")
            if v.get("waiting"):
                self.heading.setText(f"{v['slot']} of {len(self.steps)} done     ·     {v['score']} detected")
                self.guide.setText("Lower your hand. Click Ready or press Space. Wait for SNAP ONCE, then make one deliberate snap.")
                self.status.setText("You control the pace. One attempt per round. No OBS or recording.")
                self.stage.set_frame(v["image"],"LOCAL ONLY","Ready when you are","","")
                return
            if not v.get("slot"):
                return
            t=v["elapsed"]
            action="LOWER HAND" if t<1.1 else "SNAP ONCE"
            self.heading.setText(f"{v['slot']} / {len(self.steps)}     {action}     ·     {v['profile']}")
            self.guide.setText("Touch thumb and middle finger until green. Snap once, then keep thumb open and middle finger curled for half a second.")
            self.stage.set_frame(v["image"],"LOCAL ONLY",v["hint"],f"{v['camera_fps']} fps","")
            end=1.1 if t<1.1 else 6.1 if self.engine.manual else 3.5
            self.status.setText(f"{v['score']} detected     ·     {max(0.,end-t):.1f} s left     ·     No OBS or recording")
            return
        if isinstance(self.engine,ReturnCheck):
            self.show_round(v,now)
            return
        elapsed = now - self.since
        name = self.steps[self.step][0]
        if self.engine.target != name or elapsed < .12:
            return
        self.stage.set_frame(v["image"], "LOCAL ONLY", v["hint"], f"{max(0, 15-int(elapsed))} s", "")
        if v["rehearsal"] == name:
            self.matched = True
            self.status.setText(f"{name} recognized. Lower your hands for the next sign.")
        elif v["rehearsal"]:
            self.status.setText(f"Detected {v['rehearsal']}. Try {name} after playback.")
        elif self.matched or elapsed >= 15:
            self.advance()
            return
        elif not self.status.text().startswith(name+" detected"):
            self.status.setText("Lower your hands until Ready, then try the sign. You can retry within the timer.")
        if elapsed > 21:
            self.close()

    def show_round(self,v,now):
        if len(self.engine.results)!=self.step+1:
            return
        if self.engine.counts.get("completed"):
            self.advance()
            return
        phase=v["phase"]
        if phase!=self.phase:
            self.phase=phase
            self.since=now
        hidden=phase=="Hidden"
        name=self.steps[self.step][int(hidden)]
        elapsed=now-self.since
        tag="LOCAL · "+phase.upper()
        title=v["hint"] or "Lower hands until Ready"
        if phase in ("Exiting","Returning") or v["preparing"]:
            self.heading.setText(f"{self.step+1} / {len(self.steps)}     {v['active'] or v['preparing']} in motion")
            self.guide.setText("Lower your hands during the effect. Wait for the next instruction.")
            title="Hands released" if v["released"] else "Lower hands"
            self.status.setText("Only you see this. OBS is disconnected.")
        else:
            action="Return" if hidden else "Disappear"
            sign="snap" if name=="Particles" else name
            self.heading.setText(f"{self.step+1} / {len(self.steps)}     {action} with {sign}")
            if name=="Particles":
                self.guide.setText("Raise one hand. Touch thumb and middle finger until the ring is green, then flick the middle finger into your palm.")
            elif name=="Dove":
                self.guide.setText("Cross both wrists at your chest. Spread your fingers like wings and hold.")
            elif name=="Portal":
                self.guide.setText("One index finger. Start at the top and draw a full circle going "+("RIGHT (clockwise)." if hidden else "LEFT (anticlockwise)."))
            else:
                self.guide.setText("Start apart at your chest. Bring upright index fingers side by side. Curl other fingers and hold, both wrists visible.")
            if self.steps is COMBINED:
                self.status.setText("One attempt. Lower hands until Ready. Tracking continues over the mountain scene.")
            else:
                self.status.setText("Try again if needed. The camera is still tracking while you see the mountains." if hidden else "Only you see this. Lower hands until Ready, then try the sign.")
            if elapsed>=16:
                self.engine.counts[phase+"_timeout"]+=1
                self.advance()
                return
        self.stage.set_frame(v["image"],tag,title,f"{v['camera_fps']} fps","")

    def shutdown(self):
        self.timer.stop()
        self.engine.quit.set()
        self.engine.wake.set()
        self.engine.join()


def run_check(app):
    app.setQuitOnLastWindowClosed(True)
    if "--final-20" in sys.argv:
        from .final_check import run_final
        return run_final(app)
    steps=ROUNDS if "--returns" in sys.argv else PORTALS if "--portal-only" in sys.argv else STEPS
    if "--focus" in sys.argv:
        steps=FOCUS
    if "--combined" in sys.argv:
        steps=COMBINED
    if "--snap-test" in sys.argv:
        steps=range(max(1,min(500,int(sys.argv[sys.argv.index("--snap-test")+1]))))
    if "--snap-screen" in sys.argv:
        steps=range(len(SCREEN))
    if "--crow-screen" in sys.argv:
        steps=range(5)
    window = CheckWindow(steps)
    window.show()
    try:
        code = app.exec()
    finally:
        window.shutdown()
    report=dict(window.engine.results)
    if isinstance(window.engine,CrowTrials):
        report=dict(input_mode=window.engine.capture_mode,finished=window.engine.finished,
                    trials=list(report.values()))
    elif isinstance(window.engine,SnapTrials):
        trials=list(report.values())
        totals=sum(trials,Counter())
        times=[c["response_ms"] for c in trials if c["matched"]]
        totals.pop("response_ms",None)
        report=dict(profile=window.engine.profile.name,requested=len(steps),started=len(trials),
                    finished=window.engine.finished,totals=totals,
                    no_contact=sum(not c["contact"] and not c["ready"] for c in trials),
                    missed_after_green=sum(bool(c["ready"]) and not c["matched"] for c in trials),
                    response_ms=times)
        if window.engine.compare:
            report["rounds"]=[dict(c) for c in trials]
    log = json.dumps(report, indent=2)
    if sys.stdout is not None:
        print(log)
    if "--report" in sys.argv:
        Path(sys.argv[sys.argv.index("--report") + 1]).write_text(log, encoding="utf-8")
    return code
