"""Worker-owned state. Only the compositor can publish a frame to OBS."""
import queue
import threading
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Callable
from dataclasses import dataclass
import cv2
import numpy as np
from .control import Session, EFFECTS, DURATION
from .paths import WIDTH as W, HEIGHT as H
from .sample import sample
from .scene import Scene
from .renderer import Renderer
from .vision import Vision, HandWorker, room_moved
from .health import Health
from .scheduling import TrackingQoS
from .profiles import resolve, Calibration
from .capture import AUTO, MODES as FORMATS, format_name, open_stream, video_frame

@dataclass
class Preparation:
    future: Future
    complete: Callable
    label: str
    epoch: int
    started: float


class CameraMoved(Exception):
    pass


def build_scene(vision, name, frame, room, position, golden, glow, check_room):
    mask = vision.mask(frame)
    if check_room and room_moved(room, frame, mask):
        raise CameraMoved
    eyes = vision.eyes(frame) if name == "Crow" and glow else []
    return Scene(name, frame, room, mask, position, eyes, golden)


def check_background(vision, frames):
    candidate = np.median(frames, axis=0).astype(np.uint8)
    if (vision.mask(candidate) > .55).mean() > .03:
        raise ValueError("A person was detected. Step out of view and retry.")
    return candidate


def draw_portal_guide(preview, clockwise):
    """Draw only on the mirrored preview, never on the camera or output frame."""
    for angle in range(0, 360, 15):
        cv2.ellipse(preview, (640, 325), (150, 150), 0, angle, angle+5,
                    (245, 245, 245), 3, cv2.LINE_AA)
    dx = 70 if clockwise else -70
    for color, thickness in (((30, 38, 32), 10), ((142, 249, 182), 6)):
        cv2.arrowedLine(preview, (640, 150), (640+dx, 150), color, thickness,
                        cv2.LINE_AA, tipLength=.35)


def draw_snap_ring(preview,contact,progress,ready):
    center=tuple(np.mean(contact,axis=0).astype(np.int32))
    radius=37 if ready else 34
    color=(142,249,182) if ready else (132,202,255)
    cv2.circle(preview,center,radius,(36,27,24),10,cv2.LINE_AA)
    cv2.circle(preview,center,radius,color if ready or progress==0 else (96,78,67),4,cv2.LINE_AA)
    if not ready and progress>0:
        color=(255,175,192)
        cv2.ellipse(preview,center,(radius,radius),-90,0,360*min(.99,progress),color,6,cv2.LINE_AA)
    cv2.circle(preview,center,6,color,-1,cv2.LINE_AA)


@dataclass
class Rehearsal:
    """Private playback clock. Never mutates the visibility of the published feed."""
    name: str
    start: float
    returning: bool
    background: str

    def progress(self, now):
        elapsed = max(0., now - self.start)
        duration = DURATION[self.name] * .45
        if not self.returning:
            if elapsed < duration:
                return elapsed / duration
            elapsed -= duration + .3
        return min(1., 1. - elapsed / duration) if elapsed < duration else None


def device_inventory():
    from cv2_enumerate_cameras import enumerate_cameras
    devices = [i for i in enumerate_cameras(cv2.CAP_DSHOW)
               if not any(x in i.name.lower() for x in ("virtual camera","virtualcam","obs virtual","unity capture"))]
    # A friendly name and DirectShow index alone can describe a replacement device.
    # Paths stay in memory and are never written to preferences or telemetry.
    return [(i.index, i.name if sum(j.name==i.name for j in devices)==1 else f"{i.name} (device {i.index})")
            for i in devices], {i.index: getattr(i,"path",None) for i in devices}


def cameras():
    return device_inventory()[0]


def obs_installed():
    import winreg
    path=r'CLSID\{860BB310-5D01-11D0-BD3B-00A0C911CE86}\Instance'
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,path) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    with winreg.OpenKey(key,winreg.EnumKey(key,i)) as dev:
                        if 'obs virtual camera' in str(winreg.QueryValueEx(dev,'FriendlyName')[0]).lower():
                            return True
                except OSError:
                    continue
    except OSError:
        pass
    return False

class Camera(threading.Thread):
    def __init__(self,index,mode="720p",preset="Balanced"):
        self.preset=preset
        self.choice=""
        super().__init__(daemon=True)
        self.index=index
        self.mode=mode
        self.active_mode=mode
        self.input_size=None
        self.input_format=None
        self.latest=None
        self.error=""
        self.quit=threading.Event()
        self.opened=time.monotonic()
        self.stamps=deque(maxlen=30)
        self.fps=0
        self.status="Opening the camera…"
        self.last_patch=None

    def accept(self,frame,stamp):
        # Some DirectShow drivers report 30 FPS and success while emitting a
        # single black image every second when another process owns the camera.
        patch=frame[::16,::16]
        if patch.max() <= 2:
            self.status="Black frames. Close other camera apps and check the lens."
            self.stamps.clear()
            self.fps=0
            return
        if np.array_equal(self.last_patch,patch) and self.latest is not None:
            if stamp-self.latest[0]>.25:
                self.status="Frozen input · waiting for a new frame"
            return
        self.last_patch=patch.copy()
        self.stamps.append(stamp)
        if len(self.stamps)<2:
            self.status="Checking the camera stream…"
            return
        self.fps=round((len(self.stamps)-1)/max(.001,stamp-self.stamps[0]))
        if stamp-self.stamps[-2]>=.25:
            self.status="Camera too slow. Close other camera apps and retry."
            return
        self.status=""
        self.latest=(stamp,frame)

    def run(self):
        cap=None
        try:
            cap,self.active_mode,self.choice=open_stream(self.index,self.mode,self.preset,self.quit)
            while not self.quit.is_set():
                ok,frame=cap.read()
                if not ok:
                    raise RuntimeError("Camera disconnected or unavailable.")
                self.input_size=frame.shape[1::-1]
                if self.input_format is None:
                    self.input_format=format_name(cap)
                    w,h,codec=FORMATS[self.active_mode]
                    if self.input_size!=(w,h) or (self.mode!=AUTO and codec and self.input_format!=codec):
                        raise RuntimeError("Camera ignored the selected format. Choose Auto or another format.")
                frame=video_frame(frame,W,H)
                self.accept(frame,time.monotonic())
        except Exception as exc:
            self.error=str(exc)
        finally:
            if cap is not None:
                cap.release()

class Engine(threading.Thread):
    output_allowed=True
    compare=False

    def __init__(self):
        super().__init__(daemon=True)
        self.cmd=queue.SimpleQueue()
        self.events=queue.SimpleQueue()
        self.quit=threading.Event()
        self.wake=threading.Event()
        self.view={}
        self.s=Session()
        self.minimized=False
        self.qos=TrackingQoS()
        self.camera=self.output=self.hands=self.room=self.review=None
        self.start_cal=0.
        self.samples=[]
        self.practice=False
        self.guide_clockwise=None
        self.rehearsal=None
        self.golden=False
        self.eye_glow=True
        self.hint=""
        self.contact=()
        self.snap_progress=0.
        self.prearmed=self.release_ready=False
        self.last_input=0.
        self.last_hand=0.
        self.landmarks=[]
        self.trail=()
        self.last_result=0.
        self.track_started=0.
        self.fps=0
        self.demo_return=0.
        self.last_demo=""
        self.demo=None
        self.demo_only=True
        self.sample_steps=None
        self.renderer=None
        self.executor=None
        self.pending=None
        self.last_trigger=""
        self.vision=Vision()
        self.error=""
        self.obs=False
        self.source_name=""
        self.source_path=None
        self.available=[]
        self.health=Health()
        self.stalled=False
        self.retry_at=0.
        self.retry_delay=1
        self.sending=False
        self.publishing=False
        self.output_error=""
        self.capture_mode=AUTO
        self.preset="Balanced"
        self.camera_retry=0.
        self.camera_lost=False
        self.profile=resolve("Meeting")
        self.coach=None
        self.last_reason=""

    def post(self,*args):
        self.cmd.put(args)
        self.wake.set()

    def note(self,msg,kind="note"):
        self.events.put((kind,msg))

    def invalidate(self):
        self.s.epoch+=1
        self.health.started=None
        self.last_reason=""
        if self.pending:
            self.pending.future.cancel()
            self.pending=None
        if not self.practice:
            self.guide_clockwise=None
            self.coach=None
        self.hint=""
        self.contact=()
        self.snap_progress=0.
        self.prearmed=self.release_ready=False
        self.landmarks=[]
        self.trail=()
        self.last_hand=0.
        self.last_result=self.track_started=0.
        if self.rehearsal:
            self.rehearsal=None
            self.renderer.scene=None
        if self.hands:
            self.hands.latest=None

    def stop_camera(self):
        self.qos.update(False)
        self.stalled=False
        self.publishing=False
        self.close_output()
        self.health=Health()
        self.retry_at=self.camera_retry=0.
        self.retry_delay=1
        self.output_error=""
        self.camera_lost=False
        if self.camera:
            self.camera.quit.set()
            self.camera.join(.65)
            self.camera=None
        if self.hands:
            self.hands.halt()
            # MediaPipe closes its native tasks through a Python executor.
            # Do not abandon it while the interpreter is shutting down.
            self.hands.join()
            self.hands=None
        self.demo_only=True
        self.room=self.review=None
        self.samples.clear()
        self.start_cal=self.demo_return=0
        self.practice=False
        self.s.reset()
        self.invalidate()
        if self.renderer:
            self.renderer.scene=None

    def close_output(self):
        out,self.output=self.output,None
        self.health.remote=self.sending=False
        self.health.output.stamps.clear()
        if out is not None:
            try:
                out.close()
            except Exception as exc:
                self.output_error=str(exc)

    def connect_output(self):
        from .output import ObsOutput
        if not self.publishing or self.demo_only or not self.output_allowed:
            return
        self.output=ObsOutput()

    def stop_output(self):
        self.publishing=False
        self.close_output()
        self.retry_delay=1
        self.retry_at=0.
        self.output_error=""

    def send_output(self,final,now):
        if not self.output_allowed or not self.publishing or self.demo_only or now<self.retry_at:
            return
        if self.s.hidden:
            final=self.room
        if final is None:
            return
        try:
            if self.output is None:
                self.obs=obs_installed()
                if not self.obs:
                    raise RuntimeError("OBS Virtual Camera is not registered.")
                self.connect_output()
            self.output.send(final)
            self.health.delivered(time.monotonic())
            if not self.sending and self.output_error:
                self.note("OBS output restored. Check the receiving preview.")
            self.sending=True
            self.output_error=""
            self.retry_delay=1
            self.retry_at=0.
        except Exception as exc:
            self.close_output()
            self.health.failures+=1
            if self.retry_delay==1:
                self.note("Local only. Retrying OBS. "+str(exc),"warning")
            self.output_error=str(exc)
            self.retry_at=now+self.retry_delay
            self.retry_delay=min(8,self.retry_delay*2)

    def recover_camera(self,now):
        """Keep the saved room on output. Never auto-select a different device."""
        if not self.camera_lost:
            self.camera_lost=True
            self.health.remote=False
            self.practice=False
            self.review=None
            self.start_cal=0
            self.samples.clear()
            self.invalidate()
            if self.s.busy:
                self.s.phase="Hidden"
            self.note("Camera interrupted. Retrying the selected camera.","warning")
            self.camera_retry=now+2
        self.camera.quit.set()
        if now<self.camera_retry or self.camera.is_alive():
            return
        self.camera_retry=now+4
        try:
            self.available,paths=device_inventory()
            if (self.source_path and paths.get(self.camera.index)==self.source_path and
                    (self.camera.index,self.source_name) in self.available):
                # A settings change is pending until an explicit stop/start.
                old=self.camera
                self.camera=Camera(old.index,old.mode,old.preset)
                self.camera.start()
        except Exception as exc:
            self.note(str(exc),"warning")

    def prepare(self,label,fn,complete,*args):
        """Only one request can be committed. GPU operations stay on the engine."""
        if self.executor is None:  # Direct, deterministic use without a running thread.
            future=Future()
            try:
                future.set_result(fn(*args))
            except Exception as exc:
                future.set_exception(exc)
        else:
            future=self.executor.submit(fn,*args)
        self.pending=Preparation(future,complete,label,self.s.epoch,time.monotonic())
        if self.executor is None:
            self.finish_preparation()

    def finish_preparation(self):
        job=self.pending
        if not job:
            return
        if job.epoch!=self.s.epoch:
            self.invalidate()
            return
        if time.monotonic()-job.started > (5 if job.label=="Room" else 2):
            self.invalidate()
            self.note(job.label+" took too long. Please retry.","warning")
            return
        if not job.future.done():
            return
        self.pending=None
        try:
            job.complete(job.future.result())
        except CameraMoved:
            self.room=None
            self.s.reset()
            self.invalidate()
            self.note("The camera moved. Capture your empty room again.","warning")
        except Exception as exc:
            self.invalidate()
            self.note(f"{job.label} · {exc}", "warning")

    def begin(self,name,origin,frame,position=None):
        if self.practice or self.start_cal or self.review is not None or self.pending:
            return
        if origin=="demo":
            if not self.demo_only:
                return
            self.renderer.load(Scene(name,*self.demo,golden=self.golden))
            self.s.reset()
            self.s.active=name
            self.s.phase="Exiting"
            self.s.start=time.monotonic()
            self.demo_return=0
            self.last_demo=name
            self.invalidate()
            return
        if self.demo_only or frame is None:
            return
        if not self.s.permits(name,origin,time.monotonic()):
            if origin=="manual":
                if self.s.hidden and name!=self.s.active:
                    self.note("Return with "+self.s.active+" before switching effects.")
                elif self.s.busy:
                    self.note("Wait for the transition to finish.")
                else:
                    self.note("Enable "+name+" and apply Manual mode first.")
            return
        if self.room is None:
            self.note("Calibrate an empty room before enabling exits.","warning")
            return
        effect=self.s.active if self.s.hidden else name
        if effect!=name:
            position=None

        def commit(scene):
            if not self.s.permits(name,origin,time.monotonic()):
                return
            self.renderer.load(scene)
            if self.s.begin(name,origin,time.monotonic()):
                self.last_trigger=name
                self.health.counts[f"{origin}_{self.s.phase}_{effect}_via_{name}"]+=1
                trigger_time=self.health.started
                self.invalidate()
                self.health.started=trigger_time

        # A diagnostic may use the built-in mountain as its empty room.
        check=not self.s.hidden and (self.demo is None or self.room is not self.demo[1])
        self.prepare(effect,build_scene,commit,self.vision,effect,frame,self.room,position,
                     self.golden,self.eye_glow,check)

    def rehearse(self, name, frame, position=None, returning=False):
        if not self.practice or self.s.busy or frame is None or self.rehearsal or self.pending:
            return
        self.invalidate()
        room = self.room if self.room is not None else self.demo[1]
        background = "saved room" if self.room is not None else "mountain backdrop"
        def commit(scene):
            self.renderer.load(scene)
            self.rehearsal = Rehearsal(name, time.monotonic(), returning, background)
            direction = "clockwise · return" if returning else "anticlockwise · exit and return"
            action = direction if name=="Portal" and position is not None else "exit and return"
            self.hint = f"{name} · {action} · {background}"
        self.prepare(name,build_scene,commit,self.vision,name,frame,room,position,
                     self.golden,self.eye_glow,False)

    def command(self,args,frame,now):
        op,*data=args
        if op=="minimized":
            # Suppress rendering the private preview, without ending Practice
            # or changing an armed, paused or hidden session.
            self.minimized=bool(data[0])
        elif op=="panel":
            self.s.panel=data[0]
            if not self.s.panel and (self.practice or self.review is not None or self.start_cal
                                     or (self.pending and self.pending.label=="Room")):
                self.practice=False
                self.review=None
                self.start_cal=0
                self.samples.clear()
                self.invalidate()
        elif op=="pause" and self.s.mode=="Gesture":
            self.s.paused=bool(data[0])
            self.invalidate()
        elif op=="refresh_devices":
            self.available=cameras()
            self.obs=obs_installed()
        elif op=="stop_output":
            self.stop_output()
        elif op=="publish":
            if (not self.camera or self.demo_only or not self.output_allowed or self.publishing
                    or frame is None or self.camera_lost or self.stalled or self.practice
                    or self.start_cal or self.review is not None or self.s.busy or self.pending):
                self.note("Finish setup and check the private preview first.","warning")
                return
            self.obs=obs_installed()
            if not self.obs:
                self.note("Set up OBS Virtual Camera first.","warning")
                return
            self.publishing=True
            self.retry_at=0.
            self.retry_delay=1
        elif op=="reconnect" and self.camera and self.output_allowed and self.publishing:
            self.close_output()
            self.retry_at=0.
            self.retry_delay=1
        elif op=="receiver" and self.sending:
            self.health.remote=bool(data[0]) and not (self.camera_lost or self.stalled)
        elif op=="settings":
            self.golden,self.eye_glow=data[:2]
            profile=resolve(*data[3:5]) if len(data)>=5 else self.profile
            if len(data)>5:
                self.capture_mode=data[5]
            if len(data)>6:
                self.preset=data[6]
            if len(data)>2 and (self.s.snap_return!=data[2] or profile!=self.profile):
                self.s.snap_return=data[2]
                self.profile=profile
                self.invalidate()
        elif op=="snap_cal":
            if self.publishing:
                self.note("Stop meeting output before calibrating Snap.","warning")
                return
            if self.coach:
                self.coach=None
            elif self.demo_only or frame is None or self.s.busy or self.start_cal or self.review is not None or self.pending:
                self.note("Start the camera and finish the current action first.","warning")
                return
            else:
                self.practice=True
                self.guide_clockwise=None
                self.coach=Calibration(now)
            self.invalidate()
        elif op=="start":
            if self.camera:
                return
            self.stop_camera()
            self.available,paths=device_inventory()
            if (data[0],data[1]) not in self.available:
                self.note("Camera selection changed. Choose the device again.","warning")
                return
            self.source_path=paths.get(data[0])
            self.source_name=data[1]
            self.camera=Camera(data[0],self.capture_mode,self.preset)
            self.camera.start()
            self.demo_only=False
            self.last_input=0.
            if self.executor:
                self.executor.submit(self.vision.get,"person")
                if self.eye_glow:
                    self.executor.submit(self.vision.get,"face")
            self.note("Opening "+self.source_name)
        elif op=="stop":
            self.stop_camera()
            self.note("Camera stopped. Sample scene only.")
        elif op=="reset":
            self.s.reset()
            self.practice=False
            self.demo_return=0
            self.start_cal=0
            self.review=None
            self.samples.clear()
            self.invalidate()
            self.renderer.scene=None
            self.note("Reset to Normal.")
        elif op=="demo":
            self.begin(data[0],"demo",None)
        elif op=="rehearse" and not self.coach:
            if self.practice and self.guide_clockwise is not None:
                self.guide_clockwise=None
                self.invalidate()
            self.rehearse(data[0],frame)
        elif op=="portal_guide" and self.practice and not self.coach:
            self.guide_clockwise=False if self.guide_clockwise is None else None
            self.invalidate()
        elif op=="apply":
            mode,enabled=data[:2]
            watch=len(data)>2 and data[2]
            if self.practice or self.start_cal or self.review is not None or self.pending:
                self.note("Finish practice or calibration before applying a mode.","warning")
                return
            if mode!="Normal" and (self.demo_only or frame is None or self.room is None):
                self.note("Start the camera and calibrate your room first.","warning")
                return
            if self.s.busy and mode!="Normal":
                self.note("Wait until the transition finishes.","warning")
                return
            if mode=="Gesture" and self.s.hidden and self.s.active not in enabled:
                self.note("Enable "+self.s.active+" to recognize its return gesture.","warning")
                return
            self.practice=False
            self.demo_return=0
            self.s.arm(mode,enabled,now,watch)
            self.invalidate()
            self.note(mode,"watching" if self.s.watching else "applied")
        elif op=="extend":
            if self.s.extend(now):
                self.note("Gesture session extended by one hour.")
        elif op in ("manual","return"):
            target=self.s.active if op=="return" else data[0]
            self.begin(target,op,frame)
        elif op=="calibrate":
            if self.publishing:
                self.note("Stop meeting output before capturing the room.","warning")
                return
            if self.demo_only or frame is None or self.s.phase!="Live":
                self.note("Start the camera and return to live video first.","warning")
                return
            self.practice=False
            self.s.reset()
            self.invalidate()
            self.samples.clear()
            self.review=None
            self.start_cal=now
            if self.executor:
                self.executor.submit(self.vision.get,"person")
        elif op=="accept" and self.review is not None:
            self.room=self.review
            self.review=None
            self.note("Room saved in memory. Choose a mode and press Apply.")
        elif op=="cancel":
            self.start_cal=0
            self.samples.clear()
            self.review=None
            self.practice=False
            self.invalidate()
        elif op=="practice":
            if self.demo_only or frame is None or self.s.busy or self.start_cal or self.review is not None:
                self.note("Start the camera and finish calibration first.","warning")
                return
            self.practice=not self.practice
            self.invalidate()

    def calibration(self,frame,stamp,now):
        elapsed=now-self.start_cal
        if (stamp-self.start_cal >= 2.85 and now-stamp < .25 and len(self.samples)<9
                and (not self.samples or stamp-self.samples[-1][0] >= .11)):
            self.samples.append((stamp,frame.copy()))
        if elapsed>=4.:
            self.start_cal=0
            if (len(self.samples)<4 or self.samples[-1][0]-self.samples[0][0]<.55
                    or now-stamp >= .25):
                self.samples.clear()
                self.note("Too few fresh camera frames. Check the webcam and retry.","warning")
                return
            frames=[f for _,f in self.samples]
            self.samples.clear()
            self.prepare("Room",check_background,self.review_room,self.vision,frames)

    def review_room(self,candidate):
        self.review=candidate

    def gesture_direction(self):
        return self.guide_clockwise if self.practice else self.s.hidden

    def gesture_effects(self):
        if self.coach:
            return {"Particles"}
        if self.practice and self.guide_clockwise is not None:
            return {"Portal"}
        return set(EFFECTS) if self.practice else self.s.listening()

    inspect_crow=False

    def observe_result(self,when,result,hands):
        if self.coach:
            self.coach.observe(when,result,hands)
            if self.coach.fired:
                self.hint="Snap detected · lower your hands"
            return True
        return False

    def tracking(self,frame,stamp,now):
        if self.coach and self.coach.advance(now):
            if self.coach.done:
                if self.coach.candidate:
                    self.profile=self.coach.profile
                    self.note(self.coach.candidate,"personal")
                self.note(self.coach.message,"calibration")
                self.coach=None
            self.invalidate()
            return
        enabled=self.gesture_effects()
        releasing=self.s.busy and self.s.tracking_enabled and not self.practice
        if releasing and self.release_ready:
            return
        if (not enabled and not releasing) or self.start_cal or self.review is not None or self.rehearsal:
            return
        if not self.hands:
            self.hands=HandWorker()
            self.hands.compare=self.compare
            self.hands.inspect_crow=self.inspect_crow
            self.hands.start()
        if not self.track_started:
            self.track_started=now
            self.hint="Starting hand tracking · lower hands briefly"
        if stamp!=self.last_hand and (not releasing or stamp-self.last_hand>=.075):
            self.hands.profile=self.coach.profile if self.coach else self.profile
            self.last_hand=stamp
            self.hands.submit(frame,self.s.epoch,enabled,self.gesture_direction(),stamp,self.prearmed)
        while not self.hands.answer.empty():
            epoch,when,result,hands,error=self.hands.answer.get()
            if epoch!=self.s.epoch:
                continue
            if error:
                self.s.mode="Normal"
                self.s.watching=False
                self.s.deadline=0
                self.practice=False
                self.invalidate()
                self.note("Tracking paused. "+error,"warning")
                return
            if self.inspect_crow:
                self.observe_delivery(when,result,now-when,when<=self.last_result)
            if now-when>.24:
                self.health.stale+=1
                continue
            if when<=self.last_result:
                continue
            self.health.inference.tick(now)
            self.health.inference_ms=round(max(0,now-when)*1000)
            self.last_result=when
            if releasing:
                self.release_ready=result.released
                continue
            self.landmarks=hands
            self.trail=result.trail
            self.contact=result.contact
            self.snap_progress=result.progress
            self.hint=result.hint
            self.last_reason=result.reason
            if self.observe_result(when,result,hands):
                continue
            if result.name:
                p=result.origin
                position=(W-p[0],p[1]) if p is not None else None
                if self.practice:
                    self.rehearse(result.name,frame,position,result.clockwise)
                else:
                    self.health.recognized+=1
                    self.begin(result.name,"gesture",frame,position)
                    if self.pending or self.s.busy:
                        self.health.started=now
                return
        if now-(self.last_result or self.track_started) > .7:
            self.landmarks=[]
            self.trail=()
            self.contact=()
            self.hint="Tracking delayed · lower hands and retry"

    def process(self,now):
        raw=self.camera.latest if self.camera else None
        stamp,frame=raw or (0,None)
        if self.camera and (self.camera.error or now-(stamp or self.camera.opened)>(1.5 if stamp else 10)):
            self.recover_camera(now)
            frame=None
        elif self.camera_lost and frame is not None and now-stamp<.25:
            self.camera_lost=False
            self.invalidate()
            self.note("Camera restored. Check framing before the next effect.")
        elif self.camera_lost:
            frame=None
        was_busy=self.s.busy
        event=self.s.tick(now)
        if was_busy and not self.s.busy:
            ready=self.release_ready and self.s.tracking_enabled and now-self.last_input<.25
            self.invalidate()
            # Carry only the fact of release. Discard all old poses, snap
            # contacts, trajectories and queued results at the epoch boundary.
            self.prearmed=ready
        if event:
            self.invalidate()
            self.note(event,event)
        # Input commands from the GUI can never be composited into a frame.
        while not self.cmd.empty():
            args=self.cmd.get()
            try:
                if (args[0] in ("calibrate","practice","manual","return","rehearse","publish")
                        and frame is not None and now-stamp>=.25
                        and not (self.practice and args[0]=="practice")):
                    self.note("Waiting for fresh camera frames. Please retry.","warning")
                    continue
                self.command(args,frame,now)
                if args[0] in ('start','stop'):
                    frame=None
            except Exception as exc:
                self.note(str(exc),"warning")
        show_preview=self.s.panel and not self.minimized
        if self.demo_only:
            if self.s.hidden:
                if not self.demo_return:
                    self.demo_return=now+.5
                elif now>=self.demo_return:
                    self.s.begin(self.s.active,"return",now)
                    self.demo_return=0
            live,room=self.demo[:2]
        else:
            if frame is None:
                safe=self.room if self.s.hidden else None
                if self.camera_lost and self.last_input:
                    self.send_output(safe if safe is not None else np.zeros((H,W,3),np.uint8),now)
                self.publish(cv2.flip(safe,1) if safe is not None and show_preview else None,now,False)
                return
            self.last_input=stamp
            self.health.age_ms=round(max(0,now-stamp)*1000)
            if now-stamp>=.25 and not self.stalled:
                self.stalled=True
                self.health.remote=False
                self.invalidate()
            elif self.stalled and now-stamp<.25:
                self.stalled=False
                self.invalidate()
            live,room=frame,self.room
            if self.pending and now-stamp<.25:
                self.finish_preparation()
            if self.start_cal:
                self.calibration(frame,stamp,now)
            elif self.pending:
                self.hint="Preparing "+self.pending.label+"…"
            elif now-stamp<.25:
                self.tracking(frame,stamp,now)
            elif not self.rehearsal:
                self.landmarks=[]
                self.trail=()
                self.contact=()
                self.release_ready=False
                self.hint="Camera stalled · waiting for a fresh frame"
        if self.s.busy:
            start=time.monotonic()
            progress=self.s.progress(start)
            final=self.renderer.render(progress)
            # Ease from the final reconstructed cutout back to the current frame.
            if self.s.phase=="Exiting" and progress < .035 and not self.demo_only:
                u=progress/.035
                blend=u*u*(3-2*u)
                final=cv2.addWeighted(final,blend,self.renderer.scene.frame,1.-blend,0.)
            elif self.s.phase=="Returning" and progress < .075 and not self.demo_only:
                u=progress/.075
                blend=u*u*(3-2*u)
                final=cv2.addWeighted(final,blend,live,1.-blend,0.)
            elapsed=time.monotonic()-start
            self.health.rendered(start+elapsed,elapsed,self.renderer)
        else:
            self.health.last_render=None
            if not self.rehearsal and (not self.demo_only or not self.s.hidden):
                self.renderer.scene=None
            final=room if self.s.hidden else live
        self.send_output(final,now)
        # Mirror only the private preview. Overlays are never sent to OBS.
        preview=final
        if self.review is not None:
            preview=self.review
        if self.practice:
            preview=frame
            if self.rehearsal:
                progress=self.rehearsal.progress(time.monotonic())
                if progress is None:
                    if self.guide_clockwise is not None:
                        self.guide_clockwise=not self.guide_clockwise
                    self.invalidate()
                else:
                    preview=self.renderer.render(progress)
        if not self.demo_only and show_preview:
            preview=cv2.flip(preview,1)
            if not self.rehearsal and (self.practice or self.s.listening()):
                if self.practice and self.guide_clockwise is not None:
                    draw_portal_guide(preview,self.guide_clockwise)
                elif not self.practice and "Portal" in self.s.listening() and (self.trail or self.s.hidden):
                    draw_portal_guide(preview,self.s.hidden)
                for hand in self.landmarks:
                    for finger in (1,5,9,13,17):
                        pts=hand[[0,*range(finger,finger+4)]].astype(np.int32)
                        cv2.polylines(preview,[pts],False,(235,222,100),3,cv2.LINE_AA)
                        cv2.circle(preview,tuple(pts[-1]),8,(239,155,223),-1,cv2.LINE_AA)
                if self.trail:
                    cv2.polylines(preview,[np.asarray(self.trail,np.int32)],False,(252,120,172),5,cv2.LINE_AA)
                    cv2.circle(preview,tuple(np.asarray(self.trail[0],np.int32)),12,(142,249,182),3,cv2.LINE_AA)
                if self.contact and now-self.last_result<.24:
                    ready=self.last_reason=="ready" or self.hint.startswith("Snap ready")
                    fraction=self.snap_progress
                    if fraction and not ready:
                        # Interpolate the arc only. Green requires a measured arm event.
                        fraction+=min(.10,max(0.,now-self.last_result))/self.profile.contact_time
                    draw_snap_ring(preview,self.contact,fraction,ready)
        self.publish(preview if show_preview else None,now,self.demo_only or now-stamp<.25)

    def publish(self,frame,now,ready):
        if self.sample_steps is not None and self.demo_only:
            event=(self.s.active,self.s.phase)
            if not self.sample_steps or self.sample_steps[-1]!=event:
                self.sample_steps.append(event)
        source=dict(size=getattr(self.camera,"input_size",None),format=getattr(self.camera,"input_format",None),
                    mode=getattr(self.camera,"mode",None),active=getattr(self.camera,"active_mode",None),
                    requested=self.capture_mode,choice=getattr(self.camera,"choice",""),
                    preset=getattr(self.camera,"preset",self.preset))
        self.view=dict(image=frame,ready=ready,publishing=self.publishing,camera=not self.demo_only,output=self.output is not None,
            camera_status=(getattr(self.camera,"error","") or "Camera interrupted · retrying") if self.camera_lost else getattr(self.camera,"status",""),
            camera_fps=getattr(self.camera,"fps",0) if ready else 0,
            health=dict(self.health.snapshot(now),scheduling=self.qos.status,source=source),sending=self.sending,output_error=self.output_error,
            profile=self.profile.name,coach=self.coach.prompt(now) if self.coach else "",
            coach_msg=self.coach.message if self.coach else "",
            retry=max(0,int(self.retry_at-now+.999)),paused=self.s.paused,
            mode=self.s.mode,phase=self.s.phase,active=self.s.active,enabled=set(self.s.enabled),
            deadline=self.s.deadline,calibrated=self.room is not None,review=self.review is not None,
            countdown=max(1,4-int(now-self.start_cal)) if self.start_cal else 0,
            watching=self.s.watching,listening=bool(self.s.listening()) and not self.practice,
            guide_clockwise=self.guide_clockwise,
            preparing=self.pending.label if self.pending else "",snap_return=self.s.snap_return,
            trigger=self.last_trigger,contact=bool(self.contact),released=self.release_ready,
            rehearsal=self.rehearsal.name if self.rehearsal else "",
            practice=self.practice,hint=self.hint,fps=self.fps,renderer=self.renderer.label,
            problem=self.renderer.problem,obs=self.obs,devices=self.available)

    def sync_tracking_policy(self):
        self.qos.update(bool(self.camera and not self.camera_lost and
                             (self.s.tracking_enabled or self.practice)))

    def run(self):
        try:
            self.demo=sample()
            self.renderer=Renderer()
            self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="Scene")
            # Compile drivers' first-use draw paths before any camera is opened.
            if self.renderer.ctx:
                for name in EFFECTS:
                    self.renderer.load(Scene(name,*self.demo))
                    self.renderer.render(.4)
                self.renderer.scene=None
            try:
                self.available=cameras()
                self.obs=obs_installed()
            except Exception as exc:
                self.note(str(exc),"warning")
            last=time.monotonic()
            deadline=last
            previous_hz=0
            count=0
            while not self.quit.is_set():
                now=time.monotonic()
                try:
                    self.process(now)
                    self.sync_tracking_policy()
                except Exception as exc:
                    # On a rendering failure preserve the hidden state. Never
                    # substitute a live frame without an explicit return/reset.
                    if self.s.busy:
                        self.s.phase="Hidden"
                    self.practice=False
                    self.invalidate()
                    self.note(str(exc),"warning")
                    self.quit.wait(.20)
                count+=1
                if now-last>=1:
                    self.fps=round(count/(now-last))
                    count=0
                    last=now
                hz=30 if self.camera or self.s.busy else 6
                # Correct for scheduler delay instead of accumulating it across frames.
                deadline=now+1/hz if hz!=previous_hz else deadline+1/hz
                if abs(deadline-time.monotonic())>.1 and hz==30:
                    deadline=time.monotonic()
                previous_hz=hz
                if self.wake.wait(max(0,deadline-time.monotonic())):
                    previous_hz=0
                self.wake.clear()
        except Exception as exc:
            self.note("Engine failed. "+str(exc),"warning")
        finally:
            self.stop_camera()
            if self.executor:
                self.executor.shutdown(wait=True,cancel_futures=True)
            self.vision.close()
            if self.renderer:
                self.renderer.close()
